"""Phase 5 Review Engine: Hypothesis state machine, Contradiction disposition, and Evidence Gap resolution."""

from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    AuditEvent,
    CaseMembership,
    Contradiction,
    EvidenceGap,
    EvidenceRecord,
    Hypothesis,
    ReviewDecision,
    User,
)

VALID_HYPOTHESIS_TRANSITIONS: dict[str, set[str]] = {
    "PROPOSED": {"UNDER_REVIEW", "NEEDS_INFORMATION", "ACCEPTED", "REJECTED", "SUPERSEDED"},
    "UNDER_REVIEW": {"NEEDS_INFORMATION", "ACCEPTED", "REJECTED", "SUPERSEDED"},
    "NEEDS_INFORMATION": {"UNDER_REVIEW", "ACCEPTED", "REJECTED", "SUPERSEDED"},
    "ACCEPTED": {"SUPERSEDED"},
    "REJECTED": {"SUPERSEDED"},
    "SUPERSEDED": set(),
}


def decide_hypothesis(
    db: Session,
    hyp: Hypothesis,
    reviewer_id: str,
    target_status: str,
    rationale: str,
    expected_version: int | None = None,
    idempotency_key: str | None = None,
    correction_notes: str | None = None,
) -> tuple[Hypothesis, ReviewDecision]:
    """Validate state transition, concurrency version, source evidence, and persist immutable decision."""
    if idempotency_key:
        existing_dec = db.scalar(
            select(ReviewDecision).where(
                ReviewDecision.target_type == "hypothesis",
                ReviewDecision.target_id == hyp.id,
                ReviewDecision.idempotency_key == idempotency_key,
            )
        )
        if existing_dec:
            return hyp, existing_dec

    if expected_version is not None and hyp.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Concurrent modification conflict: expected version {expected_version}, current is {hyp.version}.",
        )

    current_status = hyp.review_status or "PROPOSED"
    if target_status not in VALID_HYPOTHESIS_TRANSITIONS.get(current_status, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid review transition from '{current_status}' to '{target_status}'.",
        )

    if target_status in {"REJECTED", "NEEDS_INFORMATION"} and len(rationale.strip()) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Rejection or information request requires a clear rationale.",
        )

    if target_status == "ACCEPTED":
        if not hyp.source_evidence_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cannot accept a finding without supporting source evidence references.",
            )
        found_ev = db.scalars(
            select(EvidenceRecord).where(
                EvidenceRecord.id.in_(hyp.source_evidence_ids),
            )
        ).all()
        if len({e.id for e in found_ev}) != len(set(hyp.source_evidence_ids)):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Referenced source evidence is missing.",
            )
        reviewer = db.get(User, reviewer_id)
        if not reviewer or reviewer.role != "admin":
            needed_cases = {e.case_id for e in found_ev}
            member_cases = set(
                db.scalars(
                    select(CaseMembership.case_id).where(
                        CaseMembership.user_id == reviewer_id,
                        CaseMembership.case_id.in_(needed_cases),
                    )
                ).all()
            )
            if needed_cases != member_cases:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Reviewer lacks access to one or more referenced source evidence records.",
                )

    now = datetime.now(timezone.utc)
    decision_map = {
        "ACCEPTED": "approved",
        "REJECTED": "rejected",
        "NEEDS_INFORMATION": "needs_more_evidence",
        "UNDER_REVIEW": "pending",
        "SUPERSEDED": "rejected",
    }

    dec = ReviewDecision(
        case_id=hyp.case_id,
        target_type="hypothesis",
        target_id=hyp.id,
        decision=decision_map[target_status],
        reviewer_id=reviewer_id,
        rationale=rationale,
        version=hyp.version + 1,
        idempotency_key=idempotency_key,
        correction_notes=correction_notes,
        decided_at=now,
    )
    db.add(dec)
    db.flush()

    hyp.review_status = target_status
    hyp.status = "accepted" if target_status == "ACCEPTED" else target_status.lower()
    hyp.version += 1
    hyp.review_decision_id = dec.id

    db.add(
        AuditEvent(
            case_id=hyp.case_id,
            actor_id=reviewer_id,
            action="hypothesis_reviewed",
            resource_type="hypothesis",
            resource_id=hyp.id,
            details={
                "event_text": f"Finding '{hyp.title or hyp.subject_identifier}' marked {target_status}",
                "status": "completed" if target_status == "ACCEPTED" else "pending_review" if target_status == "NEEDS_INFORMATION" else "rejected",
                "new_review_status": target_status,
                "decision_id": dec.id,
            },
        )
    )
    db.flush()
    return hyp, dec


def dispose_contradiction(
    db: Session,
    contradiction: Contradiction,
    reviewer_id: str,
    disposition: str,
    reason: str,
    expected_version: int | None = None,
) -> Contradiction:
    if expected_version is not None and contradiction.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Contradiction version conflict: expected {expected_version}, got {contradiction.version}.",
        )
    now = datetime.now(timezone.utc)
    contradiction.disposition = disposition
    contradiction.disposition_reason = reason
    contradiction.reviewer_id = reviewer_id
    contradiction.version += 1
    contradiction.reviewed_at = now

    db.add(
        AuditEvent(
            case_id=contradiction.case_id,
            actor_id=reviewer_id,
            action="contradiction_disposed",
            resource_type="contradiction",
            resource_id=contradiction.id,
            details={
                "event_text": f"Contradiction marked {disposition}",
                "status": "completed",
                "disposition": disposition,
            },
        )
    )
    db.flush()
    return contradiction


def resolve_evidence_gap(
    db: Session,
    gap: EvidenceGap,
    reviewer_id: str,
    new_status: str,
    notes: str,
    expected_version: int | None = None,
) -> EvidenceGap:
    if expected_version is not None and gap.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Evidence gap version conflict: expected {expected_version}, got {gap.version}.",
        )
    now = datetime.now(timezone.utc)
    history = list(gap.resolution_history or [])
    history.append(
        {
            "from_status": gap.review_status,
            "to_status": new_status,
            "reviewer_id": reviewer_id,
            "notes": notes,
            "at": now.isoformat(),
        }
    )
    gap.resolution_history = history
    gap.review_status = new_status
    gap.version += 1
    if new_status in {"RESOLVED", "WAIVED"}:
        gap.resolved_at = now

    db.add(
        AuditEvent(
            case_id=gap.case_id,
            actor_id=reviewer_id,
            action="evidence_gap_updated",
            resource_type="evidence_gap",
            resource_id=gap.id,
            details={
                "event_text": f"Evidence gap ({gap.gap_type}) -> {new_status}",
                "status": "completed" if new_status in {"RESOLVED", "WAIVED"} else "pending_review",
            },
        )
    )
    db.flush()
    return gap
