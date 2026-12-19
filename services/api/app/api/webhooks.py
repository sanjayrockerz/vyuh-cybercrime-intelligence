"""Provider-facing webhooks. Authenticated by platform signature/secret, not user login.

Safety rules: only threads already registered (investigator-approved) on a case are ingested;
unknown senders are ignored, never auto-created (no scope expansion).
"""
import hashlib
import logging
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.contracts.messaging import InboundMessageEvent, MessagingProvider
from app.connectors import get_connector
from app.connectors.whatsapp import WhatsAppCloudConnector
from app.core.config import Settings, get_settings
from app.db.session import SessionLocal, get_db
from app.services.conversation_agent import run_turn
from app.services.workflow_engine import enqueue_evidence_job
from app.models.entities import (AuditEvent, CaseMembership, Conversation, EvidenceEvent,
                                 EvidenceRecord, Message)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
log = logging.getLogger("vyuh.webhooks")


def ingest_event(db: Session, ev: InboundMessageEvent) -> tuple[str, str | None]:
    conv = db.scalar(select(Conversation).where(
        Conversation.provider == ev.provider.value,
        Conversation.external_thread_id == ev.sender_external_id,
        Conversation.consent_opt_in.is_(True),
        Conversation.status.in_(["active"]),   # paused/completed conversations are not auto-processed
    ))
    if conv is None:
        return "ignored_unregistered_or_inactive_thread", None
    if db.scalar(select(Message.id).where(Message.provider == ev.provider.value,
                                          Message.provider_message_id == ev.provider_message_id)):
        return "duplicate", None
    lead = db.scalar(select(CaseMembership).where(CaseMembership.case_id == conv.case_id,
                                                  CaseMembership.case_role == "lead_io"))
    if lead is None:
        return "ignored_no_lead_investigator", None

    msg = Message(conversation_id=conv.id, provider=ev.provider.value,
                  provider_message_id=ev.provider_message_id, direction="inbound",
                  sender_external_id=ev.sender_external_id, body_text=ev.body_text,
                  delivery_status="received", occurred_at=ev.occurred_at)
    db.add(msg); db.flush()
    # digest binds provider+id+text so repeated identical text is still sealed as separate evidence
    digest = hashlib.sha256(f"{ev.provider.value}:{ev.provider_message_id}:{ev.body_text}".encode()).hexdigest()
    rec = EvidenceRecord(case_id=conv.case_id, source_message_id=msg.id, evidence_type="chat_export",
                         title=f"Inbound {ev.provider.value} message {ev.provider_message_id}",
                         raw_content=ev.body_text, sha256_digest=digest, hash_algorithm="sha256",
                         device_particulars={"provider": ev.provider.value,
                                             "provider_event_id": ev.provider_event_id,
                                             "via": "webhook"},
                         acquired_by_id=lead.user_id, bsa_63_part_a_ready=True)
    db.add(rec); db.flush()
    db.add(EvidenceEvent(evidence_record_id=rec.id, event_type="t0_ingested", actor_id=lead.user_id,
                         notes=f"Inbound {ev.provider.value} webhook event sealed."))
    db.add(AuditEvent(case_id=conv.case_id, actor_id=None, action="inbound_webhook_ingested",
                      resource_type="message", resource_id=msg.id,
                      details={"provider": ev.provider.value, "provider_message_id": ev.provider_message_id}))
    if ev.provider == MessagingProvider.WHATSAPP_CLOUD:   # user message opens 24h service window
        conv.csw_expires_at = ev.occurred_at + timedelta(hours=24)
    elif ev.provider == MessagingProvider.TELEGRAM_BOT:   # user started the bot: replies allowed (no 24h rule)
        conv.csw_expires_at = ev.occurred_at + timedelta(days=365)
    enqueue_evidence_job(db, conv.case_id, rec.id, idempotency_key=f"webhook-{rec.id}")
    return "ingested", msg.id


def _apply_delivery_updates(db: Session, connector, payload: dict) -> int:
    n = 0
    for up in connector.parse_delivery_updates(payload):
        m = db.scalar(select(Message).where(Message.provider == connector.provider.value,
                                            Message.provider_message_id == up.provider_message_id,
                                            Message.direction == "outbound"))
        if m:
            m.delivery_status, m.error_code, m.error_detail = up.status, up.error_code, up.error_message
            n += 1
    return n


def _agent_turns(message_ids: list[str], settings: Settings):
    with SessionLocal() as db:   # own session: runs after the webhook has already returned 200
        for mid in message_ids:
            try:
                run_turn(db, settings, mid)
            except Exception:
                db.rollback(); log.exception("agent turn failed for %s", mid)


async def _handle(request: Request, provider: MessagingProvider, bg: BackgroundTasks, db: Session, settings: Settings):
    connector = get_connector(provider)
    raw = await request.body()
    if connector is None or not connector.verify_request(request.headers, raw, settings):
        raise HTTPException(status_code=403, detail="Webhook authentication failed.")
    payload = await request.json()
    pairs = [ingest_event(db, ev) for ev in connector.parse_inbound(payload)]
    results = [p[0] for p in pairs]
    updated = _apply_delivery_updates(db, connector, payload)
    db.commit()
    new_ids = [p[1] for p in pairs if p[1]]
    if new_ids:
        bg.add_task(_agent_turns, new_ids, settings)
    log.info("%s webhook: %s, delivery_updates=%d", provider.value, results, updated)
    return {"processed": results, "delivery_updates": updated}   # always 200 so the platform does not retry-storm


@router.get("/whatsapp")
def whatsapp_verify(mode: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"),
                    challenge: str = Query("", alias="hub.challenge"), settings: Settings = Depends(get_settings)):
    if not WhatsAppCloudConnector.verify_subscription(mode, token, settings):
        raise HTTPException(status_code=403, detail="Verification failed.")
    return PlainTextResponse(challenge)


@router.post("/whatsapp")
async def whatsapp_inbound(request: Request, bg: BackgroundTasks, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return await _handle(request, MessagingProvider.WHATSAPP_CLOUD, bg, db, settings)


@router.post("/telegram")
async def telegram_inbound(request: Request, bg: BackgroundTasks, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return await _handle(request, MessagingProvider.TELEGRAM_BOT, bg, db, settings)
