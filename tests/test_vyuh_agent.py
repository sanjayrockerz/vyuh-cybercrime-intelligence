from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.connectors import get_connector
from app.connectors.base import SendResult
from app.core.config import Settings
from app.db.base import Base
from app.models.entities import (AuditEvent, Case, CaseMembership, Conversation, Engagement, Message, User)
from app.services.conversation_agent import guardrail_check, run_turn
from app.api.webhooks import ingest_event
from packages.contracts.messaging import InboundMessageEvent, MessagingProvider as P

S = Settings(telegram_bot_api_enabled=True, telegram_bot_token="t", telegram_webhook_secret="s")


@pytest.fixture()
def db():
    eng = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(eng)
    with sessionmaker(bind=eng, expire_on_commit=False)() as d:
        yield d


@pytest.fixture()
def world(db, monkeypatch):
    u = User(username="io1", full_name="IO One", role="investigator"); db.add(u); db.flush()
    c = Case(case_number="CC-1", title="t", created_by_id=u.id); db.add(c); db.flush()
    db.add(CaseMembership(case_id=c.id, user_id=u.id, case_role="lead_io"))
    conv = Conversation(case_id=c.id, provider="telegram_bot", external_thread_id="77",
                        participant_label="suspect", consent_opt_in=True)
    db.add(conv); db.flush()
    eng = Engagement(case_id=c.id, conversation_id=conv.id, objective="Identify payment details",
                     created_by_id=u.id, status="active", approved_by_id=u.id, max_autonomous_replies=2)
    db.add(eng); db.commit()
    sent = []
    monkeypatch.setattr(get_connector(P.TELEGRAM_BOT), "send",
                        lambda s, *, to, text, template_name=None: sent.append(text) or SendResult(True, f"77:{len(sent)}"))
    return db, conv, eng, sent


def inbound(db, text, n):
    ev = InboundMessageEvent(provider=P.TELEGRAM_BOT, provider_event_id=str(n), provider_message_id=f"77:{900+n}",
                             sender_external_id="77", recipient_external_id="bot", user_initiated=True,
                             body_text=text, occurred_at=datetime.now(timezone.utc))
    status, mid = ingest_event(db, ev); db.commit()
    assert status == "ingested"
    return mid


def test_agent_replies_then_limit_escalates(world):
    db, conv, eng, sent = world
    assert run_turn(db, S, inbound(db, "Sir this investment gives 30% weekly, pay deposit today", 1)) == "reply"
    assert "UPI" in sent[0] and "https" not in sent[0]
    assert run_turn(db, S, inbound(db, "also call me for details", 2)) == "reply"
    assert run_turn(db, S, inbound(db, "so are you ready?", 3)) == "limit_reached"
    db.refresh(eng); assert eng.status == "escalated" and len(sent) == 2
    acts = [a.details["action"] for a in db.scalars(select(AuditEvent).where(AuditEvent.action == "agent_decision"))]
    assert acts == ["reply", "reply"]


def test_otp_request_escalates_without_reply(world):
    db, conv, eng, sent = world
    assert run_turn(db, S, inbound(db, "Send OTP now to verify", 1)) == "escalate"
    db.refresh(eng); assert eng.status == "escalated" and not sent


def test_paused_or_pending_engagement_stays_silent(world):
    db, conv, eng, sent = world
    eng.status = "paused"; db.commit()
    assert run_turn(db, S, inbound(db, "hello?", 1)).startswith("no_autonomy")
    assert not sent and db.scalar(select(Message).where(Message.direction == "inbound"))  # still recorded


def test_guardrails():
    assert guardrail_check("please share your OTP", S) and guardrail_check("open https://x.co", S)
    assert guardrail_check("I have paid already", S) and not guardrail_check("Which city are you in?", S)
