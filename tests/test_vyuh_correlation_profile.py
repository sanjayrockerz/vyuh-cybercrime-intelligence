from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.entities import (Case, CaseMembership, Conversation, EvidenceRecord, Message, Observation,
                                 Relationship, User)
from app.services.correlation import correlate
from app.services.profiling import build_profile, classify

NOW = datetime.now(timezone.utc)


@pytest.fixture()
def db():
    eng = create_engine("sqlite+pysqlite:///:memory:"); Base.metadata.create_all(eng)
    with sessionmaker(bind=eng, expire_on_commit=False)() as d:
        yield d


def mk(db, case, user, provider, thread, text, ind_type, value):
    conv = Conversation(case_id=case.id, provider=provider, external_thread_id=thread, participant_label=thread,
                        consent_opt_in=True); db.add(conv); db.flush()
    m = Message(conversation_id=conv.id, provider=provider, provider_message_id=f"{thread}-1", direction="inbound",
                sender_external_id=thread, body_text=text, occurred_at=NOW); db.add(m); db.flush()
    ev = EvidenceRecord(case_id=case.id, source_message_id=m.id, evidence_type="chat_export", title=f"{thread}: msg",
                        raw_content=text, sha256_digest=f"{thread}-{value}".ljust(64, "0"), hash_algorithm="sha256",
                        device_particulars={}, acquired_by_id=user.id, bsa_63_part_a_ready=True)
    db.add(ev); db.flush()
    ob = Observation(case_id=case.id, evidence_record_id=ev.id, observation_type="indicator_extraction",
                     indicator_type=ind_type, indicator_value=value, normalized_value=value.lower(),
                     summary_text=value, source_span_text=value)
    db.add(ob); db.flush()
    return conv, ev, ob


def test_exact_weak_and_isolation(db):
    u = User(username="a", full_name="A", role="investigator"); u2 = User(username="b", full_name="B", role="investigator")
    db.add_all([u, u2]); db.flush()
    c1 = Case(case_number="C1", title="t", created_by_id=u.id); c2 = Case(case_number="C2", title="t", created_by_id=u2.id)
    db.add_all([c1, c2]); db.flush()
    db.add(CaseMembership(case_id=c1.id, user_id=u.id, case_role="lead_io"))
    db.add(CaseMembership(case_id=c2.id, user_id=u2.id, case_role="lead_io"))
    _, _, _ = mk(db, c1, u, "telegram_bot", "t1", "pay deposit to scam@okaxis", "upi", "scam@okaxis")
    _, _, _ = mk(db, c2, u2, "telegram_bot", "other", "x", "upi", "scam@okaxis")   # other unit's case
    _, ev, ob = mk(db, c1, u, "whatsapp_cloud", "w1", "send to scam@okaxis", "upi", "scam@okaxis")
    assert correlate(db, c1.id, ev, {ob.indicator_value: ob}, u.id, NOW, "E") == 1     # same case only
    rel = db.scalars(select(Relationship)).one()
    assert rel.relation_type == "shared_reference" and "to_entity" and rel.to_entity == "telegram_bot:t1"
    assert correlate(db, c1.id, ev, {ob.indicator_value: ob}, u.id, NOW, "E") == 0     # idempotent
    _, ev3, ob3 = mk(db, c1, u, "whatsapp_cloud", "w2", "or scam@ybl", "upi", "scam@ybl")
    assert correlate(db, c1.id, ev3, {ob3.indicator_value: ob3}, u.id, NOW, "E") >= 1
    assert "similar_identifier" in {r.relation_type for r in db.scalars(select(Relationship))}


def test_profile_and_classification(db):
    u = User(username="a", full_name="A", role="investigator"); db.add(u); db.flush()
    c = Case(case_number="C1", title="t", created_by_id=u.id); db.add(c); db.flush()
    conv, ev, ob = mk(db, c, u, "telegram_bot", "t1",
                      "Guaranteed 30% weekly profit on crypto trading, pay deposit today to a@ybl", "upi", "a@ybl")
    p = build_profile(db, conv)
    assert p["possible_fraud_types"][0]["category"] == "investment_trading_fraud"
    assert p["possible_fraud_types"][0]["verification_status"] == "pending"
    assert p["financial_identifiers"]["upi"][0]["sources"][0]["evidence_id"] == ev.id
    assert p["payment_pressure_statements"] and "not an identification" in p["disclaimer"]
    assert classify([]) == []
