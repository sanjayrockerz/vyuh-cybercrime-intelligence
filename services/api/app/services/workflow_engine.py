"""Durable Workflow Engine backed by PostgreSQL/SQLite.

States: PENDING -> RUNNING -> (COMPLETED | RETRY_WAIT -> RUNNING | FAILED)
Supports unique idempotency keys, expiring leases, crash recovery, and concurrency protection.
"""

from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.entities import (
    AuditEvent,
    Case,
    EvidenceRecord,
    JobAttempt,
    ProcessingJob,
    WorkerHeartbeat,
)
from app.services.intelligence_pipeline import process_evidence_pipeline


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def enqueue_evidence_job(
    db: Session,
    case_id: str,
    evidence_record_id: str,
    idempotency_key: str,
    max_attempts: int = 3,
    payload: dict | None = None,
) -> ProcessingJob:
    """Transactionally enqueue a durable processing job (idempotent on key)."""
    existing = db.scalar(
        select(ProcessingJob).where(ProcessingJob.idempotency_key == idempotency_key)
    )
    if existing:
        return existing

    job = ProcessingJob(
        idempotency_key=idempotency_key,
        job_type="evidence_pipeline",
        case_id=case_id,
        evidence_record_id=evidence_record_id,
        status="PENDING",
        attempts=0,
        max_attempts=max_attempts,
        next_run_at=_utcnow(),
        payload=payload or {},
    )
    db.add(job)
    db.flush()
    return job


def reclaim_expired_leases(db: Session, now: datetime | None = None) -> int:
    """Crash recovery: reclaim RUNNING jobs whose worker lease has expired."""
    current = now or _utcnow()
    expired = db.scalars(
        select(ProcessingJob).where(
            ProcessingJob.status == "RUNNING",
            ProcessingJob.lease_expires_at.is_not(None),
            ProcessingJob.lease_expires_at < current,
        )
    ).all()

    reclaimed = 0
    for job in expired:
        prev_worker = job.worker_id or "unknown"
        if job.attempts >= job.max_attempts:
            job.status = "FAILED"
            job.last_error = f"Lease expired on worker {prev_worker}; max attempts ({job.max_attempts}) exhausted."
        else:
            backoff_sec = 2 ** max(job.attempts - 1, 0)
            job.status = "RETRY_WAIT"
            job.next_run_at = current + timedelta(seconds=backoff_sec)
            job.last_error = f"Lease expired on worker {prev_worker}; scheduled for retry."

        job.worker_id = None
        job.lease_expires_at = None

        open_attempt = db.scalar(
            select(JobAttempt)
            .where(JobAttempt.job_id == job.id, JobAttempt.status == "RUNNING")
            .order_by(JobAttempt.attempt_number.desc())
        )
        if open_attempt:
            open_attempt.status = job.status
            open_attempt.error_message = "Worker lease expired (crash recovery)."
            open_attempt.finished_at = current

        db.add(
            AuditEvent(
                case_id=job.case_id,
                actor_id=None,
                action="job_lease_reclaimed",
                resource_type="processing_job",
                resource_id=job.id,
                details={"previous_worker": prev_worker, "new_status": job.status},
            )
        )
        reclaimed += 1

    if reclaimed > 0:
        db.flush()
    return reclaimed


def claim_next_job(
    db: Session,
    worker_id: str,
    lease_seconds: int = 30,
    now: datetime | None = None,
) -> ProcessingJob | None:
    """Atomically claim one eligible PENDING or RETRY_WAIT job."""
    current = now or _utcnow()
    reclaim_expired_leases(db, now=current)

    dialect_name = db.bind.dialect.name if db.bind else "sqlite"
    stmt = (
        select(ProcessingJob)
        .where(
            ProcessingJob.status.in_(["PENDING", "RETRY_WAIT"]),
            ProcessingJob.next_run_at <= current,
        )
        .order_by(ProcessingJob.next_run_at.asc(), ProcessingJob.created_at.asc())
        .limit(1)
    )
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    candidate = db.scalar(stmt)
    if not candidate:
        return None

    lease_until = current + timedelta(seconds=lease_seconds)
    new_attempt_num = candidate.attempts + 1

    # Optimistic/atomic CAS update protects SQLite & concurrent workers
    res = db.execute(
        update(ProcessingJob)
        .where(
            ProcessingJob.id == candidate.id,
            ProcessingJob.status.in_(["PENDING", "RETRY_WAIT"]),
        )
        .values(
            status="RUNNING",
            worker_id=worker_id,
            lease_expires_at=lease_until,
            attempts=new_attempt_num,
            updated_at=current,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        return None

    db.add(
        JobAttempt(
            job_id=candidate.id,
            attempt_number=new_attempt_num,
            worker_id=worker_id,
            status="RUNNING",
            started_at=current,
        )
    )
    db.commit()
    db.refresh(candidate)
    return candidate


def complete_job(db: Session, job: ProcessingJob, worker_id: str, now: datetime | None = None) -> None:
    current = now or _utcnow()
    job.status = "COMPLETED"
    job.worker_id = None
    job.lease_expires_at = None
    job.completed_at = current
    job.last_error = None

    attempt = db.scalar(
        select(JobAttempt)
        .where(JobAttempt.job_id == job.id, JobAttempt.attempt_number == job.attempts)
    )
    if attempt:
        attempt.status = "COMPLETED"
        attempt.finished_at = current

    record_worker_heartbeat(db, worker_id=worker_id, processed_delta=1, now=current)
    db.commit()


def fail_job(
    db: Session,
    job: ProcessingJob,
    worker_id: str,
    error_message: str,
    now: datetime | None = None,
) -> None:
    current = now or _utcnow()
    if job.attempts >= job.max_attempts:
        job.status = "FAILED"
    else:
        backoff_sec = 2 ** max(job.attempts - 1, 0)
        job.status = "RETRY_WAIT"
        job.next_run_at = current + timedelta(seconds=backoff_sec)

    job.last_error = error_message
    job.worker_id = None
    job.lease_expires_at = None

    attempt = db.scalar(
        select(JobAttempt)
        .where(JobAttempt.job_id == job.id, JobAttempt.attempt_number == job.attempts)
    )
    if attempt:
        attempt.status = job.status
        attempt.error_message = error_message
        attempt.finished_at = current

    record_worker_heartbeat(db, worker_id=worker_id, failed_delta=1, now=current)
    db.commit()


def retry_failed_job(db: Session, job: ProcessingJob, actor_id: str) -> ProcessingJob:
    current = _utcnow()
    if job.status not in {"FAILED", "RETRY_WAIT"}:
        return job
    if job.attempts >= job.max_attempts:
        job.max_attempts = job.attempts + 1
    job.status = "PENDING"
    job.next_run_at = current
    job.worker_id = None
    job.lease_expires_at = None
    db.add(
        AuditEvent(
            case_id=job.case_id,
            actor_id=actor_id,
            action="job_manual_retry",
            resource_type="processing_job",
            resource_id=job.id,
            details={"event_text": f"Requeued job {job.id[:8]} for retry", "status": "pending_review"},
        )
    )
    db.commit()
    db.refresh(job)
    return job


def record_worker_heartbeat(
    db: Session,
    worker_id: str,
    processed_delta: int = 0,
    failed_delta: int = 0,
    now: datetime | None = None,
) -> None:
    current = now or _utcnow()
    hb = db.get(WorkerHeartbeat, worker_id)
    if not hb:
        hb = WorkerHeartbeat(
            worker_id=worker_id,
            status="healthy",
            last_heartbeat_at=current,
            processed_count=processed_delta,
            failed_count=failed_delta,
        )
        db.add(hb)
    else:
        hb.status = "healthy"
        hb.last_heartbeat_at = current
        hb.processed_count += processed_delta
        hb.failed_count += failed_delta


def process_one_job(
    db: Session,
    worker_id: str,
    lease_seconds: int = 30,
    fail_for_test: bool = False,
) -> ProcessingJob | None:
    """Claim and execute a single durable job end-to-end."""
    job = claim_next_job(db, worker_id=worker_id, lease_seconds=lease_seconds)
    if not job:
        return None

    try:
        if fail_for_test or (job.payload or {}).get("simulate_failure"):
            raise RuntimeError("Simulated worker processing failure.")

        case_obj = db.get(Case, job.case_id)
        evidence = db.get(EvidenceRecord, job.evidence_record_id)
        if not case_obj or not evidence:
            raise ValueError("Referenced case or evidence record no longer exists.")

        process_evidence_pipeline(
            db=db,
            case_obj=case_obj,
            evidence=evidence,
            actor_id=evidence.acquired_by_id,
        )
        complete_job(db, job, worker_id=worker_id)
    except Exception as exc:
        db.rollback()
        # Re-fetch job after rollback before recording failure
        fresh_job = db.get(ProcessingJob, job.id)
        if fresh_job:
            fail_job(db, fresh_job, worker_id=worker_id, error_message=str(exc))
            return fresh_job
    return job
