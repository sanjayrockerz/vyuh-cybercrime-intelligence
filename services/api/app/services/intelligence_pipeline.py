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
    Contradiction,
    EvidenceEvent,
    EvidenceGap,
    EvidenceRecord,
    Hypothesis,
    Observation,
    Relationship,
    RelationshipRevision,
    ReviewDecision,
)
from app.services.analysis_engine import run_bounded_analysis
from app.services.hybrid_extraction import run_hybrid_extraction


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
    created_links = 0
    if extracted_obs_by_val:
        other_obs = db.scalars(
            select(Observation).where(
                Observation.evidence_record_id != evidence.id,
                Observation.indicator_value.in_(list(extracted_obs_by_val.keys())),
            )
        ).all()

        seen_matches: set[str] = set()
        for match in other_obs:
            val = match.indicator_value or ""
            if not val or val in seen_matches:
                continue
            seen_matches.add(val)
            src_obs = extracted_obs_by_val[val]

            # Determine known observation timestamps without fabricating unknown ones
            known_obs_times = [
                t for t in (evidence.observed_at, match.observed_at) if t is not None
            ]
            first_obs = min(known_obs_times) if known_obs_times else None
            last_obs = max(known_obs_times) if known_obs_times else None

            supporting_ids = sorted({evidence.id, match.evidence_record_id})
            obs_ids = sorted({src_obs.id, match.id})
            alt_explanations = [
                "Reused device, SIM, or shared payment handle across unrelated transactions.",
                "Downstream retail/merchant POS account receiving both legitimate and disputed funds.",
            ]

            hyp = Hypothesis(
                case_id=case_obj.id,
                hypothesis_code="H4_INNOCENT_DOWNSTREAM_MERCHANT",
                subject_identifier=val,
                title=f"Shared identifier {val} across records",
                proposed_explanation=(
                    f"Identifier {val} appears in multiple records. "
                    "Do not infer guilt or identity from a matching identifier alone."
                ),
                supporting_observation_ids=obs_ids,
                conflicting_observation_ids=[],
                source_evidence_ids=supporting_ids,
                alternative_explanations=alt_explanations,
                unresolved_questions=["Verify independent bank/telecom subscriber ownership."],
                analysis_version=run.version,
                review_status="PROPOSED",
                supporting_score=1,
                refuting_score=1,
                rationale=(
                    f"Identifier {val} appears in multiple records. "
                    "Alternative explanation: reused device or payment handle; "
                    "do not infer guilt or identity from matching identifier alone."
                ),
                status="pending_review",
            )
            db.add(hyp)
            db.flush()

            rel = Relationship(
                case_id=case_obj.id,
                source_observation_id=src_obs.id,
                from_entity=ev_code,
                relation_type="shared_reference",
                to_entity=val,
                tier="tier_2_probabilistic",
                lifecycle_state="Analyzing",
                valid_time=evidence.observed_at or now,
                system_time=now,
                supporting_evidence_ids=supporting_ids,
                source_observation_ids=obs_ids,
                first_observed_at=first_obs,
                last_observed_at=last_obs,
                verification_status="pending_review",
                alternative_explanations=alt_explanations,
                contradictory_evidence_ids=[],
                valid_from=first_obs,
            )
            db.add(rel)
            db.flush()

            rev_dec = ReviewDecision(
                case_id=case_obj.id,
                target_type="relationship",
                target_id=rel.id,
                decision="pending",
                rationale=f"Proposed shared-reference link ({val}) requires independent officer verification.",
            )
            db.add(rev_dec)
            db.add(
                ReviewDecision(
                    case_id=case_obj.id,
                    target_type="hypothesis",
                    target_id=hyp.id,
                    decision="pending",
                    rationale=f"Alternative attribution hypothesis for shared identifier {val}.",
                )
            )
            db.flush()
            rel.review_decision_id = rev_dec.id

            db.add(
                RelationshipRevision(
                    relationship_id=rel.id,
                    case_id=case_obj.id,
                    revision_number=1,
                    previous_state=None,
                    new_state="Analyzing",
                    previous_verification_status=None,
                    new_verification_status="pending_review",
                    reason=f"Proposed from matching identifier {val}",
                    recorded_at=now,
                )
            )
            created_links += 1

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
        c_obs = Observation(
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
        db.add(c_obs)
        db.flush()
        db.add(
            Contradiction(
                case_id=case_obj.id,
                later_observation_id=c_obs.id,
                source_evidence_ids=[r.id for r in ev_records],
                later_timestamp=evidence.observed_at,
                explanation=f"{finding.claim_a} vs {finding.claim_b}: {finding.explanation}",
                disposition="PENDING",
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
        for g in gaps:
            existing_gap = db.scalar(
                select(EvidenceGap).where(
                    EvidenceGap.case_id == case_obj.id,
                    EvidenceGap.gap_type == g.statutory_basis,
                    EvidenceGap.review_status == "OPEN",
                )
            )
            if not existing_gap:
                db.add(
                    EvidenceGap(
                        case_id=case_obj.id,
                        gap_type=g.statutory_basis,
                        reason=f"{g.requirement}: {g.notes}",
                        evidence_ids=[evidence.id],
                        review_status="OPEN",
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
