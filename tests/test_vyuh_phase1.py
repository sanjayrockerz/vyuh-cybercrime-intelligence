"""Phase 1 tests for VYUH: persistence, permissions, malformed inputs, duplicates, evidence integrity, and messaging contracts."""

from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "services" / "api"
for p in (str(ROOT), str(API_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.services.seed import (
    DEV_FORENSIC_ID,
    DEV_INVESTIGATOR_ID,
    DEV_OUTSIDER_ID,
    DEV_VIEWER_ID,
    ensure_dev_seed_data,
)


@pytest.fixture()
def test_client(tmp_path):
    db_file = tmp_path / "test_vyuh.db"
    engine = create_engine(
        f"sqlite+pysqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as db:
        ensure_dev_seed_data(db)

    app = create_app()

    def override_get_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, app


def test_case_persistence_and_overview_metrics(test_client):
    client, _ = test_client
    headers = {"X-Dev-User-Id": DEV_INVESTIGATOR_ID}

    before = client.get("/api/v1/overview", headers=headers)
    assert before.status_code == 200
    before_count = before.json()["total_cases"]

    create_resp = client.post(
        "/api/v1/cases",
        headers=headers,
        json={
            "case_number": "TN-CCW-2026-TEST-100",
            "title": "Synthetic Mule Persistence Test",
            "scam_category": "financial_fraud",
            "reported_loss_inr": 250000.0,
            "summary": "Test persistence",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()

    fetched = client.get(f"/api/v1/cases/{created['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["case_number"] == "TN-CCW-2026-TEST-100"

    after = client.get("/api/v1/overview", headers=headers)
    assert after.status_code == 200
    assert after.json()["total_cases"] == before_count + 1


def test_permission_boundaries_and_prod_auth_isolation(test_client):
    client, app = test_client

    # Viewer cannot create a case
    viewer_resp = client.post(
        "/api/v1/cases",
        headers={"X-Dev-User-Id": DEV_VIEWER_ID},
        json={
            "case_number": "TN-CCW-2026-TEST-101",
            "title": "Unauthorized Viewer Case",
        },
    )
    assert viewer_resp.status_code == 403

    # Outsider cannot read seeded case
    cases_resp = client.get("/api/v1/cases", headers={"X-Dev-User-Id": DEV_INVESTIGATOR_ID})
    case_id = cases_resp.json()[0]["id"]

    outsider_resp = client.get(
        f"/api/v1/cases/{case_id}",
        headers={"X-Dev-User-Id": DEV_OUTSIDER_ID},
    )
    assert outsider_resp.status_code == 403

    # Investigator cannot sign BSA 63 Part B; Forensic Expert can
    reviews = client.get("/api/v1/reviews", headers={"X-Dev-User-Id": DEV_INVESTIGATOR_ID}).json()
    part_b_review = next(r for r in reviews if r["target_type"] == "bsa_63_part_b")

    inv_sign = client.post(
        f"/api/v1/reviews/{part_b_review['id']}/decide",
        headers={"X-Dev-User-Id": DEV_INVESTIGATOR_ID},
        json={"decision": "approved", "rationale": "Investigator attempting Part B"},
    )
    assert inv_sign.status_code == 403

    for_sign = client.post(
        f"/api/v1/reviews/{part_b_review['id']}/decide",
        headers={"X-Dev-User-Id": DEV_FORENSIC_ID},
        json={"decision": "approved", "rationale": "Verified SHA-256 and device metadata"},
    )
    assert for_sign.status_code == 200
    assert for_sign.json()["decision"] == "approved"

    # Production auth isolation: dev header must be rejected when vyuh_env=production
    app.dependency_overrides[get_settings] = lambda: Settings(
        vyuh_env="production", vyuh_dev_auth_enabled=True
    )
    prod_resp = client.get("/api/v1/overview", headers={"X-Dev-User-Id": DEV_INVESTIGATOR_ID})
    assert prod_resp.status_code == 401
    app.dependency_overrides.pop(get_settings, None)


def test_malformed_inputs_rejected(test_client):
    client, _ = test_client
    headers = {"X-Dev-User-Id": DEV_INVESTIGATOR_ID}

    bad_case = client.post(
        "/api/v1/cases",
        headers=headers,
        json={"case_number": "   ", "title": "Valid Title", "reported_loss_inr": -50},
    )
    assert bad_case.status_code == 422

    cases = client.get("/api/v1/cases", headers=headers).json()
    case_id = cases[0]["id"]
    bad_analysis = client.post(
        f"/api/v1/cases/{case_id}/analyze",
        headers=headers,
        json={"task_type": "unsupported_magic_mode"},
    )
    assert bad_analysis.status_code == 422


def test_evidence_integrity_and_duplicate_prevention(test_client):
    client, _ = test_client
    headers = {"X-Dev-User-Id": DEV_INVESTIGATOR_ID}
    case_id = client.get("/api/v1/cases", headers=headers).json()[0]["id"]

    raw_text = "Transfer to suspect.vpa@ybl IFSC SBIN0004321 UTR20261218999888"
    expected_sha = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

    ev_resp = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        headers=headers,
        json={
            "evidence_type": "chat_export",
            "title": "Integrity Test Artifact",
            "raw_content": raw_text,
            "device_particulars": {"device": "TestPhone"},
        },
    )
    assert ev_resp.status_code == 201
    ev_data = ev_resp.json()
    assert ev_data["sha256_digest"] == expected_sha

    # Duplicate evidence in same case rejected
    dup_ev = client.post(
        f"/api/v1/cases/{case_id}/evidence",
        headers=headers,
        json={
            "evidence_type": "chat_export",
            "title": "Duplicate Artifact",
            "raw_content": raw_text,
        },
    )
    assert dup_ev.status_code == 409

    # Bounded analysis derives observations without mutating original evidence
    analysis = client.post(
        f"/api/v1/cases/{case_id}/analyze",
        headers=headers,
        json={"task_type": "extraction"},
    )
    assert analysis.status_code == 200
    body = analysis.json()
    assert body["human_review_required"] is True
    extracted_vals = {i["value"] for i in body["indicators"]}
    assert "suspect.vpa@ybl" in extracted_vals
    assert "SBIN0004321" in extracted_vals

    # Original evidence remains untouched
    ev_list = client.get(f"/api/v1/cases/{case_id}/evidence", headers=headers).json()
    matched = next(e for e in ev_list if e["id"] == ev_data["id"])
    assert matched["raw_content"] == raw_text
    assert matched["sha256_digest"] == expected_sha


def test_messaging_duplicate_and_policy_guardrails(test_client):
    client, _ = test_client
    headers = {"X-Dev-User-Id": DEV_INVESTIGATOR_ID}

    convs = client.get("/api/v1/conversations", headers=headers).json()
    conv = convs[0]
    now_iso = datetime.now(timezone.utc).isoformat()

    inbound_payload = {
        "provider": "whatsapp_cloud",
        "provider_event_id": "evt-unique-001",
        "provider_message_id": "wamid.unique.9991",
        "sender_external_id": "919000000099",
        "recipient_external_id": "tn_ccw_bot",
        "user_initiated": True,
        "body_text": "Opt-in victim update request for case status.",
        "occurred_at": now_iso,
    }
    first = client.post(
        f"/api/v1/integrations/messaging/inbound?case_id={conv['case_id']}&conversation_id={conv['id']}",
        headers=headers,
        json=inbound_payload,
    )
    assert first.status_code == 201

    # Duplicate provider_message_id rejected
    dup = client.post(
        f"/api/v1/integrations/messaging/inbound?case_id={conv['case_id']}&conversation_id={conv['id']}",
        headers=headers,
        json=inbound_payload,
    )
    assert dup.status_code == 409

    # BNSS Sec 35 notice via WhatsApp blocked
    sec35 = client.post(
        "/api/v1/integrations/messaging/outbound",
        headers=headers,
        json={
            "provider": "whatsapp_cloud",
            "case_id": conv["case_id"],
            "conversation_id": conv["id"],
            "recipient_external_id": "919000000099",
            "message_category": "bnss_35_notice",
            "body_text": "Appear before IO",
            "idempotency_key": "idem-sec35-0001",
            "within_customer_service_window": True,
        },
    )
    assert sec35.status_code == 200
    assert sec35.json()["status"] == "blocked_policy"
    assert sec35.json()["live_transport_executed"] is False

    # Valid opt-in utility update stays disabled_stub when credentials are not configured
    valid_out = client.post(
        "/api/v1/integrations/messaging/outbound",
        headers=headers,
        json={
            "provider": "whatsapp_cloud",
            "case_id": conv["case_id"],
            "conversation_id": conv["id"],
            "recipient_external_id": "919000000099",
            "message_category": "bnss_193_status_update",
            "template_name": "tn_ccw_case_update_90d",
            "body_text": "Your complaint status has been updated.",
            "idempotency_key": "idem-valid-0002",
            "within_customer_service_window": False,
        },
    )
    assert valid_out.status_code == 200
    assert valid_out.json()["status"] == "disabled_stub"
    assert valid_out.json()["live_transport_executed"] is False
