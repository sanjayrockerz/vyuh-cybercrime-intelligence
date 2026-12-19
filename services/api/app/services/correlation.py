"""Intelligence Correlation Agent: exact vs weak identifier matches across conversations, platforms and cases.

Rules: a shared indicator is a LEAD, never proof of one individual. Cross-case matches are limited
to cases the acting officer is a member of (no leakage of other units' cases).
"""
from __future__ import annotations

import re
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (CaseMembership, Conversation, EvidenceRecord, Message, Observation,
                                 Relationship, RelationshipRevision, ReviewDecision, Hypothesis)

ALT_EXACT = [
    "Shared payment handler, mule/collection account or reused SIM used by unrelated parties.",
    "Identifier quoted by the other party (victim or impersonation) rather than owned by them.",
    "A matching identifier alone does not show that the accounts belong to the same individual.",
]
ALT_WEAK = [
    "Similarity only (same local part / same domain). Different providers can be unrelated people.",
    "Name or handle collision; coincidental or deliberately imitated naming.",
    "Treat as a weak lead for follow-up, not as a link between accounts.",
]


def _local(v: str) -> str:
    return v.split("@", 1)[0].lower()


def _domain(v: str) -> str:
    m = re.match(r"(?:https?://)?(?:www\.)?([^/\s:]+)", v.lower())
    return m.group(1) if m else ""


def weak_key(ind_type: str, value: str) -> str | None:
    t = (ind_type or "").lower()
    if t.startswith("upi") or t == "vpa" or t == "email":
        return f"{'mail' if t == 'email' else 'upi'}-local:{_local(value)}" if "@" in value else None
    if t in {"url", "website", "domain"}:
        d = _domain(value)
        return f"domain:{d}" if d else None
    return None


def account_entity(db: Session, evidence: EvidenceRecord, fallback: str) -> tuple[str, str | None]:
    """(entity label, conversation id) for the account that produced the evidence."""
    if evidence.source_message_id:
        msg = db.get(Message, evidence.source_message_id)
        conv = db.get(Conversation, msg.conversation_id) if msg else None
        if conv:
            return f"{conv.provider}:{conv.external_thread_id}", conv.id
    return fallback, None


def correlate(db: Session, case_id: str, evidence: EvidenceRecord, new_obs: dict[str, Observation],
              actor_id: str, now: datetime, ev_code: str) -> int:
    if not new_obs:
        return 0
    permitted = {case_id} | set(db.scalars(select(CaseMembership.case_id).where(CaseMembership.user_id == actor_id)))
    my_entity, my_conv = account_entity(db, evidence, ev_code)

    others = db.scalars(select(Observation).where(Observation.case_id.in_(permitted),
                                                  Observation.evidence_record_id != evidence.id,
                                                  Observation.indicator_type.is_not(None)).limit(5000)).all()
    created, seen = 0, set()
    for mine in new_obs.values():
        if not mine.indicator_type:
            continue
        mkey = (mine.indicator_type.lower(), (mine.normalized_value or mine.indicator_value or "").lower())
        mweak = weak_key(mine.indicator_type, mine.indicator_value or "")
        for o in others:
            oval = (o.normalized_value or o.indicator_value or "").lower()
            if (o.indicator_type or "").lower() == mkey[0] and oval == mkey[1]:
                level = "shared_reference"                                   # exact normalized match
            elif mweak and weak_key(o.indicator_type, o.indicator_value or "") == mweak:
                level = "similar_identifier"                                 # weaker similarity
            else:
                continue
            o_ev = db.get(EvidenceRecord, o.evidence_record_id)
            o_entity, o_conv = account_entity(db, o_ev, str(o_ev.title).split(":")[0].strip())
            if my_conv and o_conv and my_conv == o_conv:
                continue                                                      # same conversation: not a correlation
            if o.case_id != case_id:
                o_entity = f"case:{o.case_id[:8]}/{o_entity}"
            ids = tuple(sorted({mine.id, o.id}))
            sig = (level, ids)
            dup = db.scalar(select(Relationship.id).where(Relationship.case_id == case_id,
                                                          Relationship.relation_type == level,
                                                          Relationship.from_entity == my_entity,
                                                          Relationship.to_entity == o_entity,
                                                          Relationship.source_observation_ids == list(ids)))
            if sig in seen or dup:
                continue
            seen.add(sig)
            times = [t for t in (evidence.observed_at, o.observed_at) if t]
            shown = mine.indicator_value if level == "shared_reference" else f"{mine.indicator_value} ~ {o.indicator_value}"
            exact = level == "shared_reference"
            rel = Relationship(case_id=case_id, source_observation_id=mine.id, from_entity=my_entity,
                               relation_type=level, to_entity=o_entity,
                               tier="tier_1_deterministic" if exact else "tier_2_probabilistic",
                               lifecycle_state="Analyzing", valid_time=evidence.observed_at or now, system_time=now,
                               supporting_evidence_ids=sorted({evidence.id, o.evidence_record_id}),
                               source_observation_ids=list(ids),
                               first_observed_at=min(times) if times else None,
                               last_observed_at=max(times) if times else None,
                               verification_status="pending_review",
                               alternative_explanations=ALT_EXACT if exact else ALT_WEAK,
                               contradictory_evidence_ids=[], valid_from=min(times) if times else None)
            db.add(rel); db.flush()
            rd = ReviewDecision(case_id=case_id, target_type="relationship", target_id=rel.id, decision="pending",
                                rationale=f"{'Exact' if exact else 'Weak'} match on {mine.indicator_type}: {shown}. "
                                          "Accept or reject; never merged automatically.")
            db.add(rd); db.flush()
            rel.review_decision_id = rd.id
            db.add(RelationshipRevision(relationship_id=rel.id, case_id=case_id, revision_number=1,
                                        previous_state=None, new_state="Analyzing", previous_verification_status=None,
                                        new_verification_status="pending_review",
                                        reason=f"Proposed from {'exact' if exact else 'weak'} identifier match {shown}",
                                        recorded_at=now))
            if exact:
                hyp = Hypothesis(case_id=case_id, hypothesis_code="H4_INNOCENT_DOWNSTREAM_MERCHANT",
                                  subject_identifier=mine.indicator_value or "", supporting_score=1, refuting_score=1,
                                  rationale=f"Identifier {mine.indicator_value} appears in multiple records. "
                                            "Alternative explanation: reused device or payment handle; "
                                            "do not infer guilt or identity from matching identifier alone.",
                                  status="pending_review")
                db.add(hyp); db.flush()
                db.add(ReviewDecision(case_id=case_id, target_type="hypothesis", target_id=hyp.id, decision="pending",
                                      rationale=f"Alternative attribution hypothesis for shared identifier {mine.indicator_value}."))
            created += 1
    return created
