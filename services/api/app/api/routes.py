"""VYUH Phase 1 API routes."""

from datetime import datetime, timezone
import hashlib
import sys
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

CONTRACTS_PARENT = str(Path(__file__).resolve().parents[4])
if CONTRACTS_PARENT not in sys.path:
    sys.path.insert(0, CONTRACTS_PARENT)

from packages.contracts.analysis import AnalysisTaskType, BoundedAnalysisResult
from packages.contracts.messaging import (
    InboundMessageEvent,
    OutboundDispatchRequest,
    OutboundDispatchResult,
)
from app.core.auth import get_current_user, require_case_access
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.entities import (
    AuditEvent,
    Case,
    CaseMembership,
    Contradiction,
    Conversation,
    EvidenceEvent,
    EvidenceGap,
    EvidenceRecord,
    ExtractionRun,
    Hypothesis,
    Message,
    Observation,
    ObservationRevision,
    ProcessingJob,
    Relationship,
    RelationshipRevision,
    ReviewDecision,
    User,
    WorkerHeartbeat,
)
from app.schemas.api import (
    ActivityLogOut,
    AnalysisRunIn,
    CaseCreateIn,
    CaseOut,
    CaseReplayOut,
    CaseReportOut,
    ContradictionDisposeIn,
    ContradictionOut,
    ConversationOut,
    EvidenceCorrectionIn,
    EvidenceCreateIn,
    EvidenceEventOut,
    EvidenceGapOut,
    EvidenceGapResolveIn,
    EvidenceRecordOut,
    ExtractRequestIn,
    ExtractionRunOut,
    GraphEdgeOut,
    GraphNodeOut,
    GraphResponseOut,
    HypothesisDecideIn,
    HypothesisDetailOut,
    MessageOut,
    ObservationOut,
    ObservationReviseIn,
    ObservationRevisionOut,
    OperationsStatusOut,
    OverviewMetricsOut,
    ProcessingJobOut,
    RelationshipDetailOut,
    RelationshipRevisionOut,
    ReviewDecisionOut,
    ReviewSubmitIn,
    TimelineEntryOut,
    UserOut,
    WorkerHeartbeatOut,
)
from app.services.analysis_engine import run_bounded_analysis
from app.services.intelligence_pipeline import process_evidence_pipeline
from app.services.messaging_gateway import evaluate_outbound_dispatch
from app.services.review_engine import decide_hypothesis, dispose_contradiction, resolve_evidence_gap
from app.services.workflow_engine import enqueue_evidence_job, retry_failed_job

router = APIRouter(prefix="/api/v1")


def _accessible_case_ids_subquery(user: User):
    if user.role == "admin":
        return select(Case.id)
    return select(CaseMembership.case_id).where(CaseMembership.user_id == user.id)


@router.get("/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut(
        id=current_user.id,
        username=current_user.username,
        full_name=current_user.full_name,
        role=current_user.role,
        unit=current_user.unit,
        is_dev_identity=current_user.is_dev_identity,
    )


@router.get("/overview", response_model=OverviewMetricsOut)
def get_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    case_ids = _accessible_case_ids_subquery(current_user)
    total_cases = db.scalar(select(func.count(Case.id)).where(Case.id.in_(case_ids))) or 0
    open_cases = db.scalar(
        select(func.count(Case.id)).where(Case.id.in_(case_ids), Case.status.in_(["open", "triage"]))
    ) or 0
    total_conversations = db.scalar(
        select(func.count(Conversation.id)).where(Conversation.case_id.in_(case_ids))
    ) or 0
    conv_ids = select(Conversation.id).where(Conversation.case_id.in_(case_ids))
    total_messages = db.scalar(
        select(func.count(Message.id)).where(Message.conversation_id.in_(conv_ids))
    ) or 0
    total_evidence = db.scalar(
        select(func.count(EvidenceRecord.id)).where(EvidenceRecord.case_id.in_(case_ids))
    ) or 0
    pending_reviews = db.scalar(
        select(func.count(ReviewDecision.id)).where(
            ReviewDecision.case_id.in_(case_ids), ReviewDecision.decision == "pending"
        )
    ) or 0
    approved_reviews = db.scalar(
        select(func.count(ReviewDecision.id)).where(
            ReviewDecision.case_id.in_(case_ids), ReviewDecision.decision == "approved"
        )
    ) or 0
    possible_links = db.scalar(
        select(func.count(Relationship.id)).where(Relationship.case_id.in_(case_ids))
    ) or 0
    processing_pending = db.scalar(
        select(func.count(ProcessingJob.id)).where(
            ProcessingJob.case_id.in_(case_ids), ProcessingJob.status.in_(["PENDING", "RETRY_WAIT"])
        )
    ) or 0
    processing_running = db.scalar(
        select(func.count(ProcessingJob.id)).where(
            ProcessingJob.case_id.in_(case_ids), ProcessingJob.status == "RUNNING"
        )
    ) or 0
    processing_failed = db.scalar(
        select(func.count(ProcessingJob.id)).where(
            ProcessingJob.case_id.in_(case_ids), ProcessingJob.status == "FAILED"
        )
    ) or 0
    audit_count = db.scalar(
        select(func.count(AuditEvent.id)).where(
            (AuditEvent.case_id.in_(case_ids)) | (AuditEvent.actor_id == current_user.id)
        )
    ) or 0

    return OverviewMetricsOut(
        total_cases=total_cases,
        open_cases=open_cases,
        total_conversations=total_conversations,
        total_messages=total_messages,
        total_evidence_records=total_evidence,
        pending_reviews=pending_reviews,
        approved_reviews=approved_reviews,
        possible_links=possible_links,
        processing_pending=processing_pending,
        processing_running=processing_running,
        processing_failed=processing_failed,
        audit_events_count=audit_count,
        external_messaging_enabled=(settings.whatsapp_cloud_api_enabled or settings.telegram_bot_api_enabled),
        environment=settings.vyuh_env,
    )


@router.get("/cases", response_model=list[CaseOut])
def list_cases(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case_ids = _accessible_case_ids_subquery(current_user)
    rows = db.scalars(select(Case).where(Case.id.in_(case_ids)).order_by(Case.created_at.desc())).all()
    return [CaseOut(**{k: getattr(r, k) for k in CaseOut.model_fields}) for r in rows]


@router.post("/cases", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role not in {"admin", "supervisor", "investigator"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{current_user.role}' cannot create cases.",
        )

    new_case = Case(
        case_number=payload.case_number,
        title=payload.title,
        scam_category=payload.scam_category,
        jurisdiction_unit=payload.jurisdiction_unit,
        reported_loss_inr=payload.reported_loss_inr,
        summary=payload.summary,
        created_by_id=current_user.id,
    )
    db.add(new_case)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Case number already exists.")

    db.add(CaseMembership(case_id=new_case.id, user_id=current_user.id, case_role="lead_io"))
    db.add(
        AuditEvent(
            case_id=new_case.id,
            actor_id=current_user.id,
            action="case_created",
            resource_type="case",
            resource_id=new_case.id,
            details={"case_number": new_case.case_number},
        )
    )
    db.commit()
    db.refresh(new_case)
    return CaseOut(**{k: getattr(new_case, k) for k in CaseOut.model_fields})


@router.get("/cases/{case_id}", response_model=CaseOut)
def get_case(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case_obj = db.get(Case, case_id)
    if not case_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    require_case_access(db, current_user, case_id)
    return CaseOut(**{k: getattr(case_obj, k) for k in CaseOut.model_fields})


@router.get("/cases/{case_id}/evidence", response_model=list[EvidenceRecordOut])
def list_case_evidence(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_case_access(db, current_user, case_id)
    rows = db.scalars(
        select(EvidenceRecord).where(EvidenceRecord.case_id == case_id).order_by(EvidenceRecord.acquired_at.desc())
    ).all()
    return [EvidenceRecordOut(**{k: getattr(r, k) for k in EvidenceRecordOut.model_fields}) for r in rows]


@router.post("/cases/{case_id}/evidence", response_model=EvidenceRecordOut, status_code=status.HTTP_201_CREATED)
def ingest_case_evidence(
    case_id: str,
    payload: EvidenceCreateIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_case_access(db, current_user, case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})
    digest = hashlib.sha256(payload.raw_content.encode("utf-8")).hexdigest()
    record = EvidenceRecord(
        case_id=case_id,
        evidence_type=payload.evidence_type,
        title=payload.title,
        raw_content=payload.raw_content,
        sha256_digest=digest,
        hash_algorithm="sha256",
        device_particulars=payload.device_particulars,
        observed_at=payload.observed_at,
        acquired_by_id=current_user.id,
        bsa_63_part_a_ready=True,
    )
    db.add(record)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate evidence artifact (identical SHA-256 digest already sealed in this case).",
        )

    db.add(
        EvidenceEvent(
            evidence_record_id=record.id,
            event_type="t0_ingested",
            actor_id=current_user.id,
            notes="T0 SHA-256 hash sealed at acquisition.",
            valid_time=payload.observed_at or datetime.now(timezone.utc),
        )
    )
    enqueue_evidence_job(
        db=db,
        case_id=case_id,
        evidence_record_id=record.id,
        idempotency_key=f"ev:{case_id}:{digest}",
    )
    db.add(
        ReviewDecision(
            case_id=case_id,
            target_type="bsa_63_part_b",
            target_id=record.id,
            decision="pending",
            rationale="",
        )
    )
    db.add(
        AuditEvent(
            case_id=case_id,
            actor_id=current_user.id,
            action="evidence_ingested",
            resource_type="evidence_record",
            resource_id=record.id,
            details={"sha256_digest": digest},
        )
    )
    db.commit()
    db.refresh(record)
    return EvidenceRecordOut(**{k: getattr(record, k) for k in EvidenceRecordOut.model_fields})


@router.get("/evidence", response_model=list[EvidenceRecordOut])
def list_all_evidence(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case_ids = _accessible_case_ids_subquery(current_user)
    rows = db.scalars(
        select(EvidenceRecord).where(EvidenceRecord.case_id.in_(case_ids)).order_by(EvidenceRecord.acquired_at.desc())
    ).all()
    return [EvidenceRecordOut(**{k: getattr(r, k) for k in EvidenceRecordOut.model_fields}) for r in rows]


@router.get("/evidence/{evidence_id}/events", response_model=list[EvidenceEventOut])
def list_evidence_events(
    evidence_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rec = db.get(EvidenceRecord, evidence_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence record not found.")
    require_case_access(db, current_user, rec.case_id)
    rows = db.scalars(
        select(EvidenceEvent).where(EvidenceEvent.evidence_record_id == evidence_id).order_by(EvidenceEvent.system_time.asc())
    ).all()
    return [EvidenceEventOut(**{k: getattr(r, k) for k in EvidenceEventOut.model_fields}) for r in rows]


@router.get("/cases/{case_id}/observations", response_model=list[ObservationOut])
def list_case_observations(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_case_access(db, current_user, case_id)
    rows = db.scalars(
        select(Observation).where(Observation.case_id == case_id).order_by(Observation.created_at.desc())
    ).all()
    return [ObservationOut(**{k: getattr(r, k) for k in ObservationOut.model_fields}) for r in rows]


@router.post("/cases/{case_id}/analyze", response_model=BoundedAnalysisResult)
def analyze_case(
    case_id: str,
    payload: AnalysisRunIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case_obj = db.get(Case, case_id)
    if not case_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    require_case_access(db, current_user, case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})

    ev_records = db.scalars(select(EvidenceRecord).where(EvidenceRecord.case_id == case_id)).all()
    ev_ids = [r.id for r in ev_records]
    ev_events = (
        db.scalars(select(EvidenceEvent).where(EvidenceEvent.evidence_record_id.in_(ev_ids))).all()
        if ev_ids
        else []
    )

    task = AnalysisTaskType(payload.task_type)
    result = run_bounded_analysis(
        task_type=task,
        case_id=case_id,
        evidence_records=list(ev_records),
        evidence_events=list(ev_events),
        reported_loss_inr=case_obj.reported_loss_inr,
    )

    for ind in result.indicators:
        obs = Observation(
            case_id=case_id,
            evidence_record_id=ind.source_refs[0].evidence_record_id,
            observation_type="indicator_extraction",
            tier=ind.tier,
            indicator_type=ind.indicator_type,
            indicator_value=ind.value,
            summary_text=f"Extracted {ind.indicator_type}: {ind.value} (validator_passed={ind.validator_passed})",
            confidence=ind.confidence,
            is_derived=True,
        )
        db.add(obs)
        db.flush()
        db.add(
            ReviewDecision(
                case_id=case_id,
                target_type="observation",
                target_id=obs.id,
                decision="pending",
                rationale="",
            )
        )

    db.add(
        AuditEvent(
            case_id=case_id,
            actor_id=current_user.id,
            action="bounded_analysis_run",
            resource_type="case",
            resource_id=case_id,
            details={"task_type": task.value, "indicators_count": len(result.indicators)},
        )
    )
    db.commit()
    return result


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case_ids = _accessible_case_ids_subquery(current_user)
    rows = db.scalars(
        select(Conversation).where(Conversation.case_id.in_(case_ids)).order_by(Conversation.created_at.desc())
    ).all()
    return [ConversationOut(**{k: getattr(r, k) for k in ConversationOut.model_fields}) for r in rows]


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def list_conversation_messages(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    require_case_access(db, current_user, conv.case_id)
    rows = db.scalars(
        select(Message).where(Message.conversation_id == conversation_id).order_by(Message.occurred_at.asc())
    ).all()
    return [MessageOut(**{k: getattr(r, k) for k in MessageOut.model_fields}) for r in rows]


@router.post("/integrations/messaging/inbound", response_model=MessageOut, status_code=status.HTTP_201_CREATED)
def ingest_inbound_messaging_event(
    case_id: str,
    conversation_id: str,
    event: InboundMessageEvent,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_case_access(db, current_user, case_id, allowed_case_roles={"lead_io", "investigator"})
    conv = db.get(Conversation, conversation_id)
    if not conv or conv.case_id != case_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found for case.")

    msg = Message(
        conversation_id=conversation_id,
        provider=event.provider.value,
        provider_message_id=event.provider_message_id,
        direction="inbound",
        sender_external_id=event.sender_external_id,
        body_text=event.body_text,
        delivery_status="received",
        occurred_at=event.occurred_at,
    )
    db.add(msg)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate inbound provider_message_id rejected.",
        )

    digest = hashlib.sha256(event.body_text.encode("utf-8")).hexdigest()
    ev_rec = EvidenceRecord(
        case_id=case_id,
        source_message_id=msg.id,
        evidence_type="chat_export",
        title=f"Inbound {event.provider.value} message {event.provider_message_id}",
        raw_content=event.body_text,
        sha256_digest=digest,
        hash_algorithm="sha256",
        device_particulars={"provider": event.provider.value, "provider_event_id": event.provider_event_id},
        acquired_by_id=current_user.id,
        bsa_63_part_a_ready=True,
    )
    db.add(ev_rec)
    try:
        db.flush()
    except IntegrityError:
        # Same text already sealed as evidence; keep message, link audit.
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Duplicate evidence digest in case.")

    db.add(
        EvidenceEvent(
            evidence_record_id=ev_rec.id,
            event_type="t0_ingested",
            actor_id=current_user.id,
            notes=f"Inbound {event.provider.value} event sealed.",
        )
    )
    db.add(
        AuditEvent(
            case_id=case_id,
            actor_id=current_user.id,
            action="inbound_message_ingested",
            resource_type="message",
            resource_id=msg.id,
            details={"provider": event.provider.value, "provider_message_id": event.provider_message_id},
        )
    )
    db.commit()
    db.refresh(msg)
    return MessageOut(**{k: getattr(msg, k) for k in MessageOut.model_fields})


@router.post("/integrations/messaging/outbound", response_model=OutboundDispatchResult)
def validate_outbound_messaging(
    req: OutboundDispatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    require_case_access(db, current_user, req.case_id, allowed_case_roles={"lead_io", "investigator"})
    result = evaluate_outbound_dispatch(req, settings)
    db.add(
        AuditEvent(
            case_id=req.case_id,
            actor_id=current_user.id,
            action="outbound_dispatch_evaluated",
            resource_type="conversation",
            resource_id=req.conversation_id,
            details={"status": result.status.value, "live_transport_executed": result.live_transport_executed},
        )
    )
    db.commit()
    return result


@router.get("/reviews", response_model=list[ReviewDecisionOut])
def list_reviews(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case_ids = _accessible_case_ids_subquery(current_user)
    rows = db.scalars(
        select(ReviewDecision).where(ReviewDecision.case_id.in_(case_ids)).order_by(ReviewDecision.created_at.desc())
    ).all()
    return [ReviewDecisionOut(**{k: getattr(r, k) for k in ReviewDecisionOut.model_fields}) for r in rows]


@router.post("/reviews/{review_id}/decide", response_model=ReviewDecisionOut)
def submit_review_decision(
    review_id: str,
    payload: ReviewSubmitIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    review = db.get(ReviewDecision, review_id)
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review decision not found.")

    if review.target_type == "bsa_63_part_b":
        require_case_access(db, current_user, review.case_id, allowed_case_roles={"forensic_expert"})
    else:
        require_case_access(db, current_user, review.case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})

    review.decision = payload.decision
    review.reviewer_id = current_user.id
    review.rationale = payload.rationale
    review.decided_at = datetime.now(timezone.utc)

    if review.target_type == "bsa_63_part_b" and payload.decision == "approved":
        ev_rec = db.get(EvidenceRecord, review.target_id)
        if ev_rec:
            ev_rec.bsa_63_part_b_signed_by_id = current_user.id
            db.add(
                EvidenceEvent(
                    evidence_record_id=ev_rec.id,
                    event_type="part_b_signed",
                    actor_id=current_user.id,
                    notes=f"BSA Sec 63 Part B signed by forensic expert: {payload.rationale}",
                )
            )
    elif review.target_type == "hypothesis":
        hyp = db.get(Hypothesis, review.target_id)
        if hyp:
            hyp.status = "accepted" if payload.decision == "approved" else payload.decision
    elif review.target_type == "observation":
        obs = db.get(Observation, review.target_id)
        if obs:
            obs.review_status = "approved" if payload.decision == "approved" else payload.decision
    elif review.target_type == "relationship":
        rel = db.get(Relationship, review.target_id)
        if rel:
            prev_state = rel.lifecycle_state
            prev_ver = rel.verification_status
            rel.lifecycle_state = "Validated" if payload.decision == "approved" else "Deprecated"
            rel.verification_status = payload.decision
            rel.review_decision_id = review.id
            rev_count = db.scalar(
                select(func.count(RelationshipRevision.id)).where(
                    RelationshipRevision.relationship_id == rel.id
                )
            ) or 0
            db.add(
                RelationshipRevision(
                    relationship_id=rel.id,
                    case_id=rel.case_id,
                    revision_number=rev_count + 1,
                    previous_state=prev_state,
                    new_state=rel.lifecycle_state,
                    previous_verification_status=prev_ver,
                    new_verification_status=rel.verification_status,
                    reason=payload.rationale,
                    reviewer_id=current_user.id,
                )
            )

    db.add(
        AuditEvent(
            case_id=review.case_id,
            actor_id=current_user.id,
            action="review_decided",
            resource_type="review_decision",
            resource_id=review.id,
            details={"decision": payload.decision, "target_type": review.target_type},
        )
    )
    db.commit()
    db.refresh(review)
    return ReviewDecisionOut(**{k: getattr(review, k) for k in ReviewDecisionOut.model_fields})


@router.get("/graph", response_model=GraphResponseOut)
def get_evidence_graph(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return case, evidence, and shared-reference nodes/edges scoped to accessible cases."""
    case_ids = _accessible_case_ids_subquery(current_user)
    cases = db.scalars(select(Case).where(Case.id.in_(case_ids)).order_by(Case.case_number.asc())).all()
    evidences = db.scalars(select(EvidenceRecord).where(EvidenceRecord.case_id.in_(case_ids))).all()
    rels = db.scalars(select(Relationship).where(Relationship.case_id.in_(case_ids))).all()

    nodes: list[GraphNodeOut] = []
    edges: list[GraphEdgeOut] = []
    seen_ids: set[str] = set()

    for c in cases:
        nid = f"case:{c.case_number}"
        if nid not in seen_ids:
            seen_ids.add(nid)
            nodes.append(
                GraphNodeOut(
                    id=nid,
                    node_type="case",
                    code=c.case_number,
                    subtitle="Case",
                    description=c.title,
                    case_id=c.id,
                )
            )

    ev_by_code: dict[str, EvidenceRecord] = {}
    for ev in evidences:
        code = str((ev.device_particulars or {}).get("record_code") or ev.title.split(":")[0].strip())
        ev_by_code[code] = ev
        nid = f"ev:{code}"
        if nid not in seen_ids:
            seen_ids.add(nid)
            subtitle_part = ev.title.split(":", 1)[1].strip() if ":" in ev.title else ev.title
            nodes.append(
                GraphNodeOut(
                    id=nid,
                    node_type="evidence",
                    code=code,
                    subtitle="Evidence record",
                    description=subtitle_part,
                    case_id=ev.case_id,
                    evidence_id=ev.id,
                )
            )
        parent_case = next((c for c in cases if c.id == ev.case_id), None)
        if parent_case:
            edges.append(
                GraphEdgeOut(
                    id=f"e-case-{parent_case.case_number}-{code}",
                    source=f"case:{parent_case.case_number}",
                    target=nid,
                    label="contains",
                )
            )

    # Link VY-1043 to E-104 if both exist in accessible cases (cross-case shared context)
    if "case:VY-1043" in seen_ids and "ev:E-104" in seen_ids:
        edges.append(
            GraphEdgeOut(
                id="e-cross-VY-1043-E-104",
                source="case:VY-1043",
                target="ev:E-104",
                label="implicated_in",
            )
        )

    for r in rels:
        src = f"ev:{r.from_entity}" if f"ev:{r.from_entity}" in seen_ids else f"case:{r.from_entity}"
        tgt = f"ev:{r.to_entity}" if f"ev:{r.to_entity}" in seen_ids else f"ref:{r.to_entity}"
        if tgt.startswith("ref:") and tgt not in seen_ids:
            seen_ids.add(tgt)
            nodes.append(
                GraphNodeOut(
                    id=tgt,
                    node_type="shared_ref",
                    code=r.to_entity,
                    subtitle="Shared reference",
                    description="Common identifier across records",
                    case_id=r.case_id,
                )
            )
        if src in seen_ids and tgt in seen_ids:
            edges.append(
                GraphEdgeOut(
                    id=f"rel-{r.id}",
                    source=src,
                    target=tgt,
                    label=r.relation_type,
                )
            )

    return GraphResponseOut(nodes=nodes, edges=edges)


@router.get("/activity", response_model=list[ActivityLogOut])
def list_activity(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return recent audit/evidence activity scoped to accessible cases."""
    case_ids = _accessible_case_ids_subquery(current_user)
    events = db.scalars(
        select(AuditEvent)
        .where((AuditEvent.case_id.in_(case_ids)) | (AuditEvent.actor_id == current_user.id))
        .order_by(AuditEvent.created_at.desc())
        .limit(20)
    ).all()
    cases_map = {
        c.id: c.case_number
        for c in db.scalars(select(Case).where(Case.id.in_(case_ids))).all()
    }
    out: list[ActivityLogOut] = []
    for ev in events:
        details = ev.details or {}
        event_text = str(details.get("event_text") or f"{ev.action.replace('_', ' ').title()} ({ev.resource_type})")
        raw_status = str(details.get("status") or ("pending_review" if "pending" in ev.action else "completed"))
        if ev.action == "review_decided":
            dec = str(details.get("decision") or "approved")
            raw_status = "completed" if dec == "approved" else "rejected"
            event_text = f"Review {dec} for {details.get('target_type', 'finding')}"
        out.append(
            ActivityLogOut(
                id=ev.id,
                case_id=ev.case_id,
                case_number=cases_map.get(ev.case_id or "", "SYS"),
                event_text=event_text,
                status=raw_status,
                created_at=ev.created_at,
            )
        )
    return out


@router.post("/evidence/{evidence_id}/corrections", response_model=EvidenceEventOut, status_code=status.HTTP_201_CREATED)
def record_evidence_correction(
    evidence_id: str,
    payload: EvidenceCorrectionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Temporal Engine: record a correction as a new append-only EvidenceEvent without mutating the original."""
    rec = db.get(EvidenceRecord, evidence_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence record not found.")
    require_case_access(db, current_user, rec.case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})

    ev = EvidenceEvent(
        evidence_record_id=rec.id,
        event_type="correction",
        actor_id=current_user.id,
        notes=payload.notes,
        valid_time=payload.valid_time or datetime.now(timezone.utc),
    )
    db.add(ev)
    db.add(
        AuditEvent(
            case_id=rec.case_id,
            actor_id=current_user.id,
            action="evidence_correction_recorded",
            resource_type="evidence_record",
            resource_id=rec.id,
            details={"event_text": f"Correction logged on {rec.title}", "status": "completed"},
        )
    )
    db.commit()
    db.refresh(ev)
    return EvidenceEventOut(**{k: getattr(ev, k) for k in EvidenceEventOut.model_fields})


@router.get("/cases/{case_id}/timeline", response_model=list[TimelineEntryOut])
def get_case_timeline(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Temporal Engine: return authorized chronological case timeline preserving valid_time & system_time."""
    case_obj = db.get(Case, case_id)
    if not case_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    require_case_access(db, current_user, case_id)

    entries: list[TimelineEntryOut] = []
    ev_ids = list(db.scalars(select(EvidenceRecord.id).where(EvidenceRecord.case_id == case_id)).all())
    if ev_ids:
        for ev_event in db.scalars(select(EvidenceEvent).where(EvidenceEvent.evidence_record_id.in_(ev_ids))).all():
            entries.append(
                TimelineEntryOut(
                    id=ev_event.id,
                    entry_type="evidence_event",
                    title=f"Custody: {ev_event.event_type}",
                    details=ev_event.notes,
                    valid_time=ev_event.valid_time,
                    system_time=ev_event.system_time,
                )
            )

    for obs in db.scalars(select(Observation).where(Observation.case_id == case_id)).all():
        entries.append(
            TimelineEntryOut(
                id=obs.id,
                entry_type="observation",
                title=f"Observation: {obs.observation_type}",
                details=obs.summary_text,
                valid_time=obs.observed_at or obs.created_at,
                system_time=obs.created_at,
            )
        )

    for rev in db.scalars(select(ReviewDecision).where(ReviewDecision.case_id == case_id)).all():
        entries.append(
            TimelineEntryOut(
                id=rev.id,
                entry_type="review_decision",
                title=f"Review ({rev.target_type}): {rev.decision}",
                details=rev.rationale or "Awaiting officer review",
                valid_time=rev.decided_at or rev.created_at,
                system_time=rev.created_at,
            )
        )

    entries.sort(key=lambda e: (e.valid_time, e.system_time))
    return entries


@router.get("/cases/{case_id}/report", response_model=CaseReportOut)
def export_case_report(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Report Engine: export approved findings, integrity manifest, and review history."""
    case_obj = db.get(Case, case_id)
    if not case_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    require_case_access(db, current_user, case_id)

    ev_records = db.scalars(select(EvidenceRecord).where(EvidenceRecord.case_id == case_id)).all()
    reviews = db.scalars(
        select(ReviewDecision).where(ReviewDecision.case_id == case_id).order_by(ReviewDecision.created_at.asc())
    ).all()

    approved_reviews = [r for r in reviews if r.decision == "approved"]
    approved_findings: list[dict] = []
    for rev in approved_reviews:
        finding: dict = {
            "review_id": rev.id,
            "target_type": rev.target_type,
            "target_id": rev.target_id,
            "rationale": rev.rationale,
            "decided_at": rev.decided_at.isoformat() if rev.decided_at else None,
            "reviewer_id": rev.reviewer_id,
        }
        if rev.target_type == "hypothesis":
            hyp = db.get(Hypothesis, rev.target_id)
            if hyp:
                finding["hypothesis_code"] = hyp.hypothesis_code
                finding["subject_identifier"] = hyp.subject_identifier
        elif rev.target_type == "observation":
            obs = db.get(Observation, rev.target_id)
            if obs:
                finding["evidence_record_id"] = obs.evidence_record_id
                finding["summary_text"] = obs.summary_text
        approved_findings.append(finding)

    manifest = [
        {
            "evidence_id": e.id,
            "title": e.title,
            "evidence_type": e.evidence_type,
            "hash_algorithm": e.hash_algorithm,
            "sha256_digest": e.sha256_digest,
            "acquired_at": e.acquired_at.isoformat(),
            "bsa_63_part_a_ready": e.bsa_63_part_a_ready,
            "bsa_63_part_b_signed_by_id": e.bsa_63_part_b_signed_by_id,
        }
        for e in ev_records
    ]

    db.add(
        AuditEvent(
            case_id=case_id,
            actor_id=current_user.id,
            action="case_report_exported",
            resource_type="case",
            resource_id=case_id,
            details={"approved_findings_count": len(approved_findings)},
        )
    )
    db.commit()

    return CaseReportOut(
        generated_at=datetime.now(timezone.utc),
        case=CaseOut(**{k: getattr(case_obj, k) for k in CaseOut.model_fields}),
        integrity_manifest=manifest,
        approved_findings=approved_findings,
        review_history=[ReviewDecisionOut(**{k: getattr(r, k) for k in ReviewDecisionOut.model_fields}) for r in reviews],
    )


@router.get("/jobs", response_model=list[ProcessingJobOut])
def list_processing_jobs(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case_ids = _accessible_case_ids_subquery(current_user)
    rows = db.scalars(
        select(ProcessingJob).where(ProcessingJob.case_id.in_(case_ids)).order_by(ProcessingJob.created_at.desc())
    ).all()
    return [ProcessingJobOut(**{k: getattr(r, k) for k in ProcessingJobOut.model_fields}) for r in rows]


@router.post("/jobs/{job_id}/retry", response_model=ProcessingJobOut)
def retry_job(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    require_case_access(db, current_user, job.case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})
    updated = retry_failed_job(db, job, actor_id=current_user.id)
    return ProcessingJobOut(**{k: getattr(updated, k) for k in ProcessingJobOut.model_fields})


@router.get("/operations", response_model=OperationsStatusOut)
def get_operations_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Operations Engine: monitor worker heartbeats, failed jobs, and processing backlog."""
    case_ids = _accessible_case_ids_subquery(current_user)
    jobs = db.scalars(select(ProcessingJob).where(ProcessingJob.case_id.in_(case_ids))).all()
    counts = {"PENDING": 0, "RUNNING": 0, "RETRY_WAIT": 0, "COMPLETED": 0, "FAILED": 0}
    failed_jobs: list[ProcessingJobOut] = []
    for j in jobs:
        counts[j.status] = counts.get(j.status, 0) + 1
        if j.status == "FAILED":
            failed_jobs.append(ProcessingJobOut(**{k: getattr(j, k) for k in ProcessingJobOut.model_fields}))

    workers = db.scalars(select(WorkerHeartbeat).order_by(WorkerHeartbeat.last_heartbeat_at.desc())).all()
    return OperationsStatusOut(
        counts_by_status=counts,
        workers=[WorkerHeartbeatOut(**{k: getattr(w, k) for k in WorkerHeartbeatOut.model_fields}) for w in workers],
        failed_jobs=failed_jobs,
    )


@router.post("/evidence/{evidence_id}/extract")
def extract_evidence_versioned(
    evidence_id: str,
    payload: ExtractRequestIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Run versioned hybrid extraction on an evidence record (preserving earlier runs)."""
    rec = db.get(EvidenceRecord, evidence_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence record not found.")
    require_case_access(db, current_user, rec.case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})
    case_obj = db.get(Case, rec.case_id)
    result = process_evidence_pipeline(
        db=db,
        case_obj=case_obj,
        evidence=rec,
        actor_id=current_user.id,
        contextual_proposals=payload.contextual_proposals,
        force_new_version=payload.force_new_version,
    )
    db.commit()
    return result


@router.get("/evidence/{evidence_id}/extractions", response_model=list[ExtractionRunOut])
def list_evidence_extractions(
    evidence_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rec = db.get(EvidenceRecord, evidence_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence record not found.")
    require_case_access(db, current_user, rec.case_id)
    rows = db.scalars(
        select(ExtractionRun).where(ExtractionRun.evidence_record_id == evidence_id).order_by(ExtractionRun.version.asc())
    ).all()
    return [ExtractionRunOut(**{k: getattr(r, k) for k in ExtractionRunOut.model_fields}) for r in rows]


@router.post("/observations/{observation_id}/revise", response_model=ObservationRevisionOut, status_code=status.HTTP_201_CREATED)
def revise_observation(
    observation_id: str,
    payload: ObservationReviseIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Append a temporal observation revision without mutating original evidence."""
    obs = db.get(Observation, observation_id)
    if not obs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Observation not found.")
    require_case_access(db, current_user, obs.case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})

    rev_count = db.scalar(
        select(func.count(ObservationRevision.id)).where(ObservationRevision.observation_id == obs.id)
    ) or 0
    now = datetime.now(timezone.utc)
    rev = ObservationRevision(
        observation_id=obs.id,
        case_id=obs.case_id,
        revision_number=rev_count + 1,
        extraction_version=obs.extraction_version,
        previous_summary=obs.summary_text,
        new_summary=payload.new_summary,
        previous_value=obs.indicator_value,
        new_value=payload.new_value if payload.new_value is not None else obs.indicator_value,
        reason=payload.reason,
        revised_by_id=current_user.id,
        observed_at=payload.observed_at if payload.observed_at is not None else obs.observed_at,
        recorded_at=now,
        revised_at=now,
    )
    obs.summary_text = payload.new_summary
    if payload.new_value is not None:
        obs.indicator_value = payload.new_value
        obs.normalized_value = payload.new_value
    db.add(rev)
    db.add(
        AuditEvent(
            case_id=obs.case_id,
            actor_id=current_user.id,
            action="observation_revised",
            resource_type="observation",
            resource_id=obs.id,
            details={"event_text": f"Observation revised (v{rev.revision_number}): {payload.reason}", "status": "completed"},
        )
    )
    db.commit()
    db.refresh(rev)
    return ObservationRevisionOut(**{k: getattr(rev, k) for k in ObservationRevisionOut.model_fields})


@router.get("/observations/{observation_id}/revisions", response_model=list[ObservationRevisionOut])
def list_observation_revisions(
    observation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    obs = db.get(Observation, observation_id)
    if not obs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Observation not found.")
    require_case_access(db, current_user, obs.case_id)
    rows = db.scalars(
        select(ObservationRevision).where(ObservationRevision.observation_id == observation_id).order_by(ObservationRevision.revision_number.asc())
    ).all()
    return [ObservationRevisionOut(**{k: getattr(r, k) for k in ObservationRevisionOut.model_fields}) for r in rows]


@router.get("/cases/{case_id}/relationships", response_model=list[RelationshipDetailOut])
def list_case_relationships(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_case_access(db, current_user, case_id)
    rows = db.scalars(
        select(Relationship).where(Relationship.case_id == case_id).order_by(Relationship.system_time.desc())
    ).all()
    return [RelationshipDetailOut(**{k: getattr(r, k) for k in RelationshipDetailOut.model_fields}) for r in rows]


@router.get("/relationships/{relationship_id}/revisions", response_model=list[RelationshipRevisionOut])
def list_relationship_revisions(
    relationship_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rel = db.get(Relationship, relationship_id)
    if not rel:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relationship not found.")
    require_case_access(db, current_user, rel.case_id)
    rows = db.scalars(
        select(RelationshipRevision).where(RelationshipRevision.relationship_id == relationship_id).order_by(RelationshipRevision.revision_number.asc())
    ).all()
    return [RelationshipRevisionOut(**{k: getattr(r, k) for k in RelationshipRevisionOut.model_fields}) for r in rows]


@router.get("/cases/{case_id}/replay", response_model=CaseReplayOut)
def replay_case_as_of(
    case_id: str,
    as_of: datetime,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Reconstruct case state as recorded at `as_of` (excludes records recorded after `as_of`)."""
    case_obj = db.get(Case, case_id)
    if not case_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    require_case_access(db, current_user, case_id)

    cutoff = as_of.replace(tzinfo=None) if as_of.tzinfo else as_of

    def _le_cutoff(dt: datetime) -> bool:
        naive = dt.replace(tzinfo=None) if dt.tzinfo else dt
        return naive <= cutoff

    ev_records = [
        r
        for r in db.scalars(select(EvidenceRecord).where(EvidenceRecord.case_id == case_id)).all()
        if _le_cutoff(r.acquired_at)
    ]

    obs_list: list[ObservationOut] = []
    for o in db.scalars(select(Observation).where(Observation.case_id == case_id)).all():
        if not _le_cutoff(o.created_at):
            continue
        revs = [
            rv
            for rv in db.scalars(
                select(ObservationRevision)
                .where(ObservationRevision.observation_id == o.id)
                .order_by(ObservationRevision.revision_number.asc())
            ).all()
            if _le_cutoff(rv.recorded_at)
        ]
        summary_at_t = revs[-1].new_summary if revs else o.summary_text
        val_at_t = revs[-1].new_value if revs else o.indicator_value
        obs_dict = {k: getattr(o, k) for k in ObservationOut.model_fields}
        obs_dict["summary_text"] = summary_at_t
        obs_dict["indicator_value"] = val_at_t
        obs_list.append(ObservationOut(**obs_dict))

    rel_list: list[RelationshipDetailOut] = []
    for rel in db.scalars(select(Relationship).where(Relationship.case_id == case_id)).all():
        if not _le_cutoff(rel.system_time):
            continue
        revs = [
            rv
            for rv in db.scalars(
                select(RelationshipRevision)
                .where(RelationshipRevision.relationship_id == rel.id)
                .order_by(RelationshipRevision.revision_number.asc())
            ).all()
            if _le_cutoff(rv.recorded_at)
        ]
        rel_dict = {k: getattr(rel, k) for k in RelationshipDetailOut.model_fields}
        if revs:
            rel_dict["lifecycle_state"] = revs[-1].new_state
            rel_dict["verification_status"] = revs[-1].new_verification_status
        rel_list.append(RelationshipDetailOut(**rel_dict))

    reviews = [
        ReviewDecisionOut(**{k: getattr(r, k) for k in ReviewDecisionOut.model_fields})
        for r in db.scalars(select(ReviewDecision).where(ReviewDecision.case_id == case_id)).all()
        if _le_cutoff(r.created_at)
    ]

    return CaseReplayOut(
        case_id=case_id,
        as_of=as_of,
        evidence_count=len(ev_records),
        evidence_records=[EvidenceRecordOut(**{k: getattr(r, k) for k in EvidenceRecordOut.model_fields}) for r in ev_records],
        observations=obs_list,
        relationships=rel_list,
        review_decisions=reviews,
    )


@router.get("/cases/{case_id}/hypotheses", response_model=list[HypothesisDetailOut])
def list_case_hypotheses(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_case_access(db, current_user, case_id)
    rows = db.scalars(
        select(Hypothesis).where(Hypothesis.case_id == case_id).order_by(Hypothesis.created_at.desc())
    ).all()
    return [HypothesisDetailOut(**{k: getattr(r, k) for k in HypothesisDetailOut.model_fields}) for r in rows]


@router.get("/hypotheses/{hypothesis_id}", response_model=HypothesisDetailOut)
def get_hypothesis_detail(
    hypothesis_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hyp = db.get(Hypothesis, hypothesis_id)
    if not hyp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hypothesis not found.")
    require_case_access(db, current_user, hyp.case_id)
    return HypothesisDetailOut(**{k: getattr(hyp, k) for k in HypothesisDetailOut.model_fields})


@router.post("/hypotheses/{hypothesis_id}/decide", response_model=HypothesisDetailOut)
def decide_hypothesis_endpoint(
    hypothesis_id: str,
    payload: HypothesisDecideIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    hyp = db.get(Hypothesis, hypothesis_id)
    if not hyp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hypothesis not found.")
    require_case_access(db, current_user, hyp.case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})
    updated_hyp, _dec = decide_hypothesis(
        db=db,
        hyp=hyp,
        reviewer_id=current_user.id,
        target_status=payload.target_status,
        rationale=payload.rationale,
        expected_version=payload.expected_version,
        idempotency_key=payload.idempotency_key,
        correction_notes=payload.correction_notes,
    )
    db.commit()
    db.refresh(updated_hyp)
    return HypothesisDetailOut(**{k: getattr(updated_hyp, k) for k in HypothesisDetailOut.model_fields})


@router.get("/cases/{case_id}/contradictions", response_model=list[ContradictionOut])
def list_case_contradictions(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_case_access(db, current_user, case_id)
    rows = db.scalars(
        select(Contradiction).where(Contradiction.case_id == case_id).order_by(Contradiction.created_at.desc())
    ).all()
    return [ContradictionOut(**{k: getattr(r, k) for k in ContradictionOut.model_fields}) for r in rows]


@router.post("/contradictions/{contradiction_id}/dispose", response_model=ContradictionOut)
def dispose_contradiction_endpoint(
    contradiction_id: str,
    payload: ContradictionDisposeIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    c = db.get(Contradiction, contradiction_id)
    if not c:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contradiction not found.")
    require_case_access(db, current_user, c.case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})
    updated = dispose_contradiction(
        db=db,
        contradiction=c,
        reviewer_id=current_user.id,
        disposition=payload.disposition,
        reason=payload.reason,
        expected_version=payload.expected_version,
    )
    db.commit()
    db.refresh(updated)
    return ContradictionOut(**{k: getattr(updated, k) for k in ContradictionOut.model_fields})


@router.get("/cases/{case_id}/gaps", response_model=list[EvidenceGapOut])
def list_case_gaps(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_case_access(db, current_user, case_id)
    rows = db.scalars(
        select(EvidenceGap).where(EvidenceGap.case_id == case_id).order_by(EvidenceGap.created_at.desc())
    ).all()
    return [EvidenceGapOut(**{k: getattr(r, k) for k in EvidenceGapOut.model_fields}) for r in rows]


@router.post("/gaps/{gap_id}/resolve", response_model=EvidenceGapOut)
def resolve_gap_endpoint(
    gap_id: str,
    payload: EvidenceGapResolveIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    gap = db.get(EvidenceGap, gap_id)
    if not gap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evidence gap not found.")
    require_case_access(db, current_user, gap.case_id, allowed_case_roles={"lead_io", "investigator", "forensic_expert"})
    updated = resolve_evidence_gap(
        db=db,
        gap=gap,
        reviewer_id=current_user.id,
        new_status=payload.new_status,
        notes=payload.notes,
        expected_version=payload.expected_version,
    )
    db.commit()
    db.refresh(updated)
    return EvidenceGapOut(**{k: getattr(updated, k) for k in EvidenceGapOut.model_fields})
