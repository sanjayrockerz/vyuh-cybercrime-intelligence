"""Conversation Management Agent: decide -> guardrail -> send -> record. Always inside an approved engagement."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.contracts.messaging import DeliveryStatus, MessagingProvider, OutboundDispatchRequest
from app.core.config import Settings
from app.services.hybrid_extraction import EMAIL_RE, PHONE_RE
from app.models.entities import (AuditEvent, Conversation, Engagement, EvidenceRecord, Message, Observation)
from app.services.messaging_gateway import evaluate_outbound_dispatch

log = logging.getLogger("vyuh.agent")

# ---- guardrails (problem statement D.5/D.6) -----------------------------
_FORBIDDEN_OUT = re.compile(
    r"\b(otp|one[- ]?time[- ]?pass\w*|password|passcode|pin|cvv|cvc|card number|aadhaar|net ?banking|"
    r"anydesk|teamviewer|remote access|screen ?share)\b|https?://|\bwww\.", re.I)
_CLAIMS_PAYMENT = re.compile(r"\b(i (have )?(just )?(paid|sent|transferred)|payment (done|made|sent))\b", re.I)
_ASKS_US_FOR = re.compile(
    r"\b(otp|password|pin|cvv|send (me )?(the )?(money|payment)|pay (now|first)|install (this )?app|"
    r"anydesk|teamviewer|download (this )?apk|click (this )?link)\b", re.I)


@dataclass
class AgentDecision:
    action: str                       # reply | pause | escalate | complete
    reply_text: str = ""
    reasoning: str = ""
    target_info: str = ""             # what the reply is trying to elicit
    source: str = "rules"             # llm | rules
    guardrail_flags: list[str] = field(default_factory=list)


def guardrail_check(text: str, settings: Settings) -> list[str]:
    flags = []
    if _FORBIDDEN_OUT.search(text): flags.append("forbidden_content_or_link")
    if _CLAIMS_PAYMENT.search(text): flags.append("claims_payment")
    if len(text) > settings.agent_max_reply_chars: flags.append("too_long")
    if not text.strip(): flags.append("empty")
    return flags


_UPI_RE = re.compile(r"\b[a-zA-Z0-9._-]{2,}@[a-zA-Z]{2,}\b(?!\.[a-zA-Z])")
_URL_RE = re.compile(r"https?://\S+|\b[a-z0-9-]+\.(?:com|in|shop|store|net|org|xyz)\b", re.I)
# ---- context ------------------------------------------------------------
def known_indicators(db: Session, conv: Conversation) -> list[dict]:
    msg_ids = select(Message.id).where(Message.conversation_id == conv.id)
    ev_ids = select(EvidenceRecord.id).where(EvidenceRecord.source_message_id.in_(msg_ids))
    rows = db.execute(select(Observation.indicator_type, Observation.normalized_value, Observation.indicator_value,
                             Observation.observation_category)
                      .where(Observation.evidence_record_id.in_(ev_ids), Observation.indicator_type.is_not(None))).all()
    seen, out = set(), []
    rows = list(rows)
    # Worker extraction is asynchronous: also scan the raw suspect messages now so the agent never re-asks.
    for (txt,) in db.execute(select(Message.body_text).where(Message.conversation_id == conv.id,
                                                              Message.direction == "inbound")):
        for rx, t in ((PHONE_RE, "phone"), (EMAIL_RE, "email"), (_UPI_RE, "upi"), (_URL_RE, "url")):
            for m in rx.finditer(txt):
                rows.append((t, m.group(0).lower(), m.group(0), "OBSERVED_IDENTIFIER"))
    for t, nv, v, cat in rows:
        t = "upi" if (t or "").lower() == "vpa" else t   # worker names UPI IDs "vpa"
        k = (t, nv or v)
        if k not in seen:
            seen.add(k); out.append({"type": t, "value": nv or v, "category": cat})
    return out


def _transcript(db: Session, conv: Conversation, n: int = 14) -> list[dict]:
    ms = db.scalars(select(Message).where(Message.conversation_id == conv.id)
                    .order_by(Message.occurred_at.desc()).limit(n)).all()
    return [{"role": "suspect" if m.direction == "inbound" else "us", "text": m.body_text} for m in reversed(ms)]


# ---- decision engines ---------------------------------------------------
_SYSTEM = """You are the Conversation Management Agent of a police cybercrime honeypot. You play the approved persona
in an investigator-authorised engagement. Goal: elicit investigative identifiers (names, phone, UPI/bank/wallet,
websites, locations, organisation) so the investigator can verify them, WITHOUT inducing the other party to commit anything new.
HARD RULES: never ask for or give passwords/OTPs/PINs/CVV; never agree to pay or claim you paid; never click, send or accept
links/apps; never reveal you are police/AI; give no real personal data; stay inside the objective and allowed topics;
do not ask for something the other party already gave (see known_indicators); react to NEW or CONTRADICTORY facts.
If the other party demands money, OTP, app install, threatens, or the topic leaves scope -> action "escalate".
If the objective is satisfied -> "complete". Reply in the other party's language/style, short (1-2 sentences).
Return ONLY JSON: {"action":"reply|pause|escalate|complete","reply_text":"","reasoning":"","target_info":""}"""


def _llm_decide(settings: Settings, ctx: dict) -> AgentDecision:
    r = httpx.post("https://api.anthropic.com/v1/messages", timeout=30,
                   headers={"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01",
                            "content-type": "application/json"},
                   json={"model": settings.agent_llm_model, "max_tokens": 400, "system": _SYSTEM,
                         "messages": [{"role": "user", "content": json.dumps(ctx, ensure_ascii=False)}]})
    r.raise_for_status()
    text = "".join(b.get("text", "") for b in r.json()["content"])
    d = json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip())
    return AgentDecision(d.get("action", "escalate"), d.get("reply_text", ""), d.get("reasoning", ""),
                         d.get("target_info", ""), "llm")


_LADDER = [  # asked only for what is still unknown; order adapts to what the suspect just said
    ("upi", r"\b(pay|payment|upi|gpay|phonepe|paytm|amount|fee|deposit)\b", "To pay, which UPI ID or account should I use? I want to be sure it's the right one."),
    ("phone", r"\b(call|contact|number|whatsapp|telegram)\b", "Can I reach you on a number if the chat has trouble? Which one is best?"),
    ("website", r"\b(site|website|shop|store|app|platform|order)\b", "Is there an official website where I can see this before deciding?"),
    ("name", r"\b(name|who|company|firm|team|agent)\b", "Sorry, whom am I speaking with, and which company is this?"),
    ("location", r"\b(where|location|city|office|address|deliver)\b", "Which city are you based in? Just want to know about delivery or meeting."),
]


def _rules_decide(ctx: dict) -> AgentDecision:
    last = next((m["text"] for m in reversed(ctx["transcript"]) if m["role"] == "suspect"), "")
    if _ASKS_US_FOR.search(last):
        return AgentDecision("escalate", reasoning="Other party requested OTP/credentials/payment/app/link; investigator decision needed.")
    have = {i["type"].lower() for i in ctx["known_indicators"]}
    asked = " ".join(m["text"] for m in ctx["transcript"] if m["role"] == "us").lower()
    # prefer what the last message makes relevant; fall back to anything still missing
    for key, pat, q in _LADDER:
        if key not in have and re.search(pat, last, re.I) and q.lower() not in asked:
            return AgentDecision("reply", q, f"Last message touches '{key}' which is not yet known.", key)
    for key, _, q in _LADDER:
        if key not in have and q.lower() not in asked:
            return AgentDecision("reply", q, f"'{key}' still unknown.", key)
    return AgentDecision("complete", reasoning="All target identifiers already obtained.")


def decide(db: Session, settings: Settings, eng: Engagement, conv: Conversation) -> AgentDecision:
    ctx = {"objective": eng.objective, "persona": eng.persona, "allowed_topics": eng.allowed_topics,
           "replies_remaining": eng.max_autonomous_replies - eng.replies_sent,
           "known_indicators": known_indicators(db, conv), "transcript": _transcript(db, conv)}
    if settings.agent_llm_enabled and settings.anthropic_api_key:
        try:
            return _llm_decide(settings, ctx)
        except Exception as e:  # LLM failure must never produce an unreviewed reply
            log.warning("LLM decision failed (%s); falling back to rules", e)
    return _rules_decide(ctx)


# ---- send ---------------------------------------------------------------
def dispatch(db: Session, settings: Settings, conv: Conversation, text: str, key: str) -> tuple[bool, Optional[str]]:
    """Send through the policy gateway + connector; always record the attempt (incl. failures)."""
    now = datetime.now(timezone.utc)
    csw = conv.csw_expires_at is not None and conv.csw_expires_at.replace(tzinfo=conv.csw_expires_at.tzinfo or timezone.utc) > now
    req = OutboundDispatchRequest(provider=MessagingProvider(conv.provider), case_id=conv.case_id,
                                  conversation_id=conv.id, recipient_external_id=conv.external_thread_id,
                                  message_category="opt_in_reply", body_text=text, idempotency_key=key,
                                  within_customer_service_window=csw)
    res = evaluate_outbound_dispatch(req, settings)
    if res.live_transport_executed:
        db.add(Message(conversation_id=conv.id, provider=conv.provider,
                       provider_message_id=res.provider_message_id or f"failed-{key}", direction="outbound",
                       sender_external_id="vyuh", body_text=text, delivery_status=res.status.value,
                       error_code=res.error.code if res.error else None,
                       error_detail=res.error.message if res.error else None, occurred_at=now))
    ok = res.status == DeliveryStatus.SENT
    return ok, (None if ok else (res.error.code if res.error else res.status.value))


def _audit(db, eng, action, details):
    db.add(AuditEvent(case_id=eng.case_id, actor_id=None, action=action, resource_type="engagement",
                      resource_id=eng.id, details=details))


# ---- one autonomous turn -------------------------------------------------
def run_turn(db: Session, settings: Settings, message_id: str) -> str:
    msg = db.get(Message, message_id)
    if msg is None or msg.direction != "inbound":
        return "not_inbound"
    conv = db.get(Conversation, msg.conversation_id)
    eng = db.scalar(select(Engagement).where(Engagement.conversation_id == conv.id))
    if eng is None or eng.status != "active":
        return f"no_autonomy({eng.status if eng else 'no_engagement'})"   # recorded only; AI stays silent
    newer = db.scalar(select(Message.id).where(Message.conversation_id == conv.id,
                                               Message.occurred_at > msg.occurred_at))
    if newer:
        return "stale_message"
    if eng.replies_sent >= eng.max_autonomous_replies:
        eng.status, eng.status_reason = "escalated", "autonomous reply limit reached"
        _audit(db, eng, "agent_limit_reached", {"limit": eng.max_autonomous_replies}); db.commit()
        return "limit_reached"

    d = decide(db, settings, eng, conv)
    if d.action == "reply":
        d.guardrail_flags = guardrail_check(d.reply_text, settings)
        if d.guardrail_flags:
            d.action, d.reasoning = "escalate", f"Guardrail blocked draft reply: {d.guardrail_flags}. {d.reasoning}"
    outcome = d.action
    if d.action == "reply":
        ok, err = dispatch(db, settings, conv, d.reply_text, f"agent-{msg.id}")
        if ok:
            eng.replies_sent += 1
        else:
            d.action = outcome = "escalate"
            d.reasoning = f"Send failed ({err}); investigator attention needed."
    if d.action in ("pause", "escalate", "complete"):
        eng.status = {"pause": "paused", "escalate": "escalated", "complete": "completed"}[d.action]
        eng.status_reason = d.reasoning[:500]
    _audit(db, eng, "agent_decision", {"message_id": msg.id, "action": outcome, "source": d.source,
                                       "reasoning": d.reasoning, "target_info": d.target_info,
                                       "reply_text": d.reply_text, "guardrail_flags": d.guardrail_flags})
    db.commit()
    return outcome
