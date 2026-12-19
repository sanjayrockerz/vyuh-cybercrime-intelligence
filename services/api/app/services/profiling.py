"""Profiling & Reporting Agent: evidence-linked suspect-account profile + source-linked fraud classification.
Everything here is investigative intelligence pending verification, never identification of a person."""
from __future__ import annotations

import re
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (Conversation, EvidenceRecord, Message, Observation, Relationship, ReviewDecision)

TAXONOMY: dict[str, re.Pattern] = {
    "investment_trading_fraud": re.compile(r"\b(invest\w*|trading|profit|returns?|guaranteed|crypto|bitcoin|usdt|demat|ipo|forex|\d+\s?%\s?(daily|weekly|monthly)?)\b", re.I),
    "fake_job_recruitment": re.compile(r"\b(job|hiring|vacancy|salary|work from home|registration fee|interview|offer letter|recruit\w*)\b", re.I),
    "task_based_scam": re.compile(r"\b(task|like and|subscribe|review|rating|commission|prepaid|telegram group|complete \d+)\b", re.I),
    "fraudulent_ecommerce": re.compile(r"\b(order|product|delivery|cod|advance|shipping|refund|seller|discount|cheap)\b", re.I),
    "customer_care_impersonation": re.compile(r"\b(customer care|helpline|kyc|account (blocked|suspended)|bank officer|sim (block|deactivat)\w*|electricity bill|anydesk|teamviewer)\b", re.I),
    "loan_financial_service_fraud": re.compile(r"\b(loan|processing fee|instant approval|cibil|emi|pre-?approved|insurance fee)\b", re.I),
}
PAYMENT_PRESSURE = re.compile(r"\b(pay (now|first|today)|urgent|immediately|last chance|send (money|payment)|transfer|deposit|fee)\b", re.I)


def classify(messages: list[Message]) -> list[dict]:
    """Rank categories by the number of distinct suspect messages that support them; quote the sources."""
    hits: dict[str, list[dict]] = defaultdict(list)
    for m in messages:
        if m.direction != "inbound":
            continue
        for cat, pat in TAXONOMY.items():
            found = sorted({x.group(0).lower() for x in pat.finditer(m.body_text)})
            if found:
                hits[cat].append({"message_id": m.id, "matched_terms": found[:5], "excerpt": m.body_text[:160]})
    out = [{"category": c, "supporting_messages": len(v), "evidence": v[:5], "verification_status": "pending",
            "basis": "keyword rules over original suspect messages"} for c, v in hits.items()]
    return sorted(out, key=lambda x: -x["supporting_messages"])


def build_profile(db: Session, conv: Conversation) -> dict:
    msgs = db.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.occurred_at)).all()
    ev = db.scalars(select(EvidenceRecord).where(EvidenceRecord.source_message_id.in_([m.id for m in msgs]))).all() if msgs else []
    ev_by_id = {e.id: e for e in ev}
    obs = db.scalars(select(Observation).where(Observation.evidence_record_id.in_(list(ev_by_id)))).all() if ev else []

    ids: dict[str, dict] = {}
    for o in obs:
        if not o.indicator_type:
            continue
        k = f"{o.indicator_type}:{(o.normalized_value or o.indicator_value or '').lower()}"
        e = ids.setdefault(k, {"type": o.indicator_type, "value": o.normalized_value or o.indicator_value,
                               "classification": o.observation_category, "sources": []})
        e["sources"].append({"evidence_id": o.evidence_record_id, "observation_id": o.id,
                             "source_span": o.source_span_text})
    by_type: dict[str, list] = defaultdict(list)
    for e in ids.values():
        by_type[e["type"].lower()].append(e)
    contact = {t: v for t, v in by_type.items() if t in {"phone", "email", "telegram", "whatsapp"}}
    financial = {t: v for t, v in by_type.items() if t.startswith("upi") or t in {"vpa", "ifsc", "utr", "bank_account", "wallet", "crypto_wallet", "ref"}}
    sites = {t: v for t, v in by_type.items() if t in {"url", "website", "domain"}}

    obs_ids = {o.id for o in obs}
    rels = db.scalars(select(Relationship).where(Relationship.source_observation_id.in_(obs_ids))).all() if obs_ids else []
    decisions = {d.target_id: d.decision for d in db.scalars(
        select(ReviewDecision).where(ReviewDecision.target_id.in_([r.id for r in rels]))).all()} if rels else {}
    matches = [{"relationship_id": r.id, "level": "exact" if r.relation_type == "shared_reference" else "weak",
                "other_account": r.to_entity, "review": decisions.get(r.id, "pending"),
                "supporting_evidence_ids": r.supporting_evidence_ids,
                "alternative_explanations": r.alternative_explanations} for r in rels]
    contradictions = [{"observation_id": o.id, "summary": o.summary_text, "evidence_id": o.evidence_record_id}
                      for o in obs if o.observation_type == "contradiction"]
    pressure = [{"message_id": m.id, "excerpt": m.body_text[:160]} for m in msgs
                if m.direction == "inbound" and PAYMENT_PRESSURE.search(m.body_text)][:5]
    pending = sum(1 for m in matches if m["review"] == "pending")
    return {
        "conversation_id": conv.id, "case_id": conv.case_id, "platform": conv.provider,
        "account_identifier": conv.external_thread_id, "display_label": conv.participant_label,
        "names_and_aliases": by_type.get("name", []) + by_type.get("alias", []),
        "contact_identifiers": contact, "financial_identifiers": financial, "associated_websites": sites,
        "claimed_locations": by_type.get("location", []),
        "possible_fraud_types": classify(msgs), "payment_pressure_statements": pressure,
        "cross_platform_matches": matches, "contradictions": contradictions,
        "unresolved": [f"{pending} suggested account link(s) awaiting investigator decision"] if pending else [],
        "message_count": len(msgs), "evidence_references": sorted(ev_by_id),
        "verification_status": "pending" if (pending or not ids) else "partially_reviewed",
        "disclaimer": "Investigative intelligence only; not an identification of any individual.",
    }
