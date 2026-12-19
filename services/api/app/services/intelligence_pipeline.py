"""Intelligence engines for VYUH Phase 2–4: Hybrid Extraction, Correlation, Temporal, Hypothesis, and Evidence Gap.

Treats all evidence content strictly as untrusted input; never executes instructions found inside evidence.
Never infers guilt or identity from a matching identifier alone.
"""

from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.contracts.analysis import AnalysisTaskType
from app.models.entities import (
    AuditEvent,
    Case,
    EvidenceEvent,
    EvidenceRecord,
    Hypothesis,
    Observation,
    Relationship,
    RelationshipRevision,
    ReviewDecision,
)
from app.services.analysis_engine import run_bounded_analysis
from app.services.hybrid_extraction import run_hybrid_extraction


from app.services.correlation import correlate


def process_evidence_pipeline(
    db: Session,
    case_obj: Case,
    evidence: EvidenceRecord,
    actor_id: str,
    contextual_proposals: list[dict] | None = None,
    force_new_version: bool = False,
) -> dict:
    """Run Hybrid Extraction, Correlation, Hypothesis, and Evidence Gap engines for one evidence record."""
    now = datetime.now(timezone.utc)

    # 1. Hybrid Extraction Engine (Deterministic + Language + Validated Contextual + Deduplication)
    run, created_obs, extraction_errors = run_hybrid_extraction(
        db=db,
        evidence=evidence,
        contextual_proposals=contextual_proposals,
        force_new_version=force_new_version,
    )

    extracted_obs_by_val: dict[str, Observation] = {}
    for obs in created_obs:
        if obs.observation_type == "indicator_extraction" and obs.indicator_value:
            extracted_obs_by_val[obs.indicator_value] = obs

    # 2. Correlation Engine: compare authorized records (never infer guilt from match alone)
    ev_code = str(
        (evidence.device_particulars or {}).get("record_code")
        or evidence.title.split(":")[0].strip()
    )
    created_links = correlate(db, case_obj.id, evidence, extracted_obs_by_val, actor_id, now, ev_code)

    # 3. Contradiction & Evidence Gap Engine
    ev_records = list(
        db.scalars(select(EvidenceRecord).where(EvidenceRecord.case_id == case_obj.id)).all()
    )
    ev_ids = [r.id for r in ev_records]
    ev_events = (
        list(db.scalars(select(EvidenceEvent).where(EvidenceEvent.evidence_record_id.in_(ev_ids))).all())
        if ev_ids
        else []
    )

    contradiction = run_bounded_analysis(
        task_type=AnalysisTaskType.CONTRADICTION_REVIEW,
        case_id=case_obj.id,
        evidence_records=ev_records,
        evidence_events=ev_events,
        reported_loss_inr=case_obj.reported_loss_inr,
    )
    for finding in contradiction.contradictions:
        db.add(
            Observation(
                case_id=case_obj.id,
                evidence_record_id=evidence.id,
                observation_type="contradiction",
                tier="tier_2_probabilistic",
                observation_category="AI_INFERENCE",
                summary_text=f"{finding.claim_a} vs {finding.claim_b}: {finding.explanation}",
                confidence=0.75,
                language_code=run.language_detected,
                observed_at=evidence.observed_at,
                extraction_run_id=run.id,
                extraction_version=run.version,
                extraction_method="contradiction_engine",
                review_status="pending_review",
                ambiguity_flag=True,
                is_derived=True,
            )
        )

    completeness = run_bounded_analysis(
        task_type=AnalysisTaskType.EVIDENCE_COMPLETENESS,
        case_id=case_obj.id,
        evidence_records=ev_records,
        evidence_events=ev_events,
        reported_loss_inr=case_obj.reported_loss_inr,
    )
    gaps = [item for item in completeness.completeness_items if not item.satisfied]
    if gaps:
        gap_summary = "; ".join(f"{g.requirement} ({g.statutory_basis})" for g in gaps)
        db.add(
            Observation(
                case_id=case_obj.id,
                evidence_record_id=evidence.id,
                observation_type="completeness_gap",
                tier="tier_1_deterministic",
                observation_category="OBSERVED_IDENTIFIER",
                summary_text=f"Identified {len(gaps)} evidence gap(s): {gap_summary}",
                confidence=1.0,
                language_code=run.language_detected,
                observed_at=evidence.observed_at,
                extraction_run_id=run.id,
                extraction_version=run.version,
                extraction_method="gap_engine",
                review_status="auto_logged",
                is_derived=True,
            )
        )

    db.add(
        AuditEvent(
            case_id=case_obj.id,
            actor_id=actor_id,
            action="evidence_pipeline_completed",
            resource_type="evidence_record",
            resource_id=evidence.id,
            details={
                "event_text": f"Extraction v{run.version} completed for {evidence.title} ({len(extracted_obs_by_val)} indicators, {created_links} links)",
                "status": "pending_review" if created_links > 0 else "completed",
                "extraction_version": run.version,
                "language": run.language_detected,
                "indicators_count": len(extracted_obs_by_val),
                "links_count": created_links,
            },
        )
    )

    return {
        "extraction_run_id": run.id,
        "extraction_version": run.version,
        "language": run.language_detected,
        "indicators_count": len(extracted_obs_by_val),
        "links_count": created_links,
        "gaps_count": len(gaps),
        "errors": extraction_errors,
    }
