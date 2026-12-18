"""Phase 5 tests: Hypothesis lifecycle, Contradiction disposition, Evidence Gap resolution, Concurrency, and E2E acceptance."""

import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
API_DIR = ROOT / "services" / "api"
WORKER_DIR = ROOT / "services" / "worker"
for p in (str(ROOT), str(API_DIR), str(WORKER_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.entities import Hypothesis
from app.services.seed import DEV_INVESTIGATOR_ID, DEV_OUTSIDER_ID, DEV_VIEWER_ID, ensure_dev_seed_data
from app.services.workflow_engine import process_one_job


@pytest.fixture()
def p5_env(tmp_path):
    pg_url = os.getenv("TEST_DATABASE_URL")
    if pg_url:
        engine = create_engine(pg_url, future=True)
    else:
        db_file = tmp_path / "test_vyuh_p5.db"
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
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with SessionFactory() as db:
        ensure_dev_seed_data(db)

    app = create_app()

    def override_get_db():
        with SessionFactory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, SessionFactory


def test_hypothesis_transitions_concurrency_idempotency_and_auth(p5_env):
    client, SessionFactory = p5_env
    inv = {"X-Dev-User-Id": DEV_INVESTIGATOR_ID}
    outsider = {"X-Dev-User-Id": DEV_OUTSIDER_ID}
    viewer = {"X-Dev-User-Id": DEV_VIEWER_ID}

    cases = client.get("/api/v1/cases", headers=inv).json()
    case1 = next(c for c in cases if c["case_number"] == "VY-1042")
    hyps = client.get(f"/api/v1/cases/{case1['id']}/hypotheses", headers=inv).json()
    assert len(hyps) >= 1
    h = hyps[0]
    assert h["review_status"] == "PROPOSED"

    # Unauthorized review attempts
    assert (
        client.post(
            f"/api/v1/hypotheses/{h['id']}/decide",
            headers=outsider,
            json={"target_status": "ACCEPTED", "rationale": "Outsider attempt"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/hypotheses/{h['id']}/decide",
            headers=viewer,
            json={"target_status": "ACCEPTED", "rationale": "Viewer attempt"},
        ).status_code
        == 403
    )

    # Valid transition: PROPOSED -> NEEDS_INFORMATION (with idempotency key)
    r1 = client.post(
        f"/api/v1/hypotheses/{h['id']}/decide",
        headers=inv,
        json={
            "target_status": "NEEDS_INFORMATION",
            "rationale": "Need subscriber KYC",
            "expected_version": h["version"],
            "idempotency_key": "idem-hyp-001",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["review_status"] == "NEEDS_INFORMATION"
    assert r1.json()["version"] == h["version"] + 1

    # Duplicate submission with same idempotency_key returns idempotently without bumping version
    r_dup = client.post(
        f"/api/v1/hypotheses/{h['id']}/decide",
        headers=inv,
        json={
            "target_status": "NEEDS_INFORMATION",
            "rationale": "Need subscriber KYC",
            "expected_version": h["version"],
            "idempotency_key": "idem-hyp-001",
        },
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["version"] == h["version"] + 1

    # Concurrent review attempt with stale expected_version -> 409 Conflict
    r_stale = client.post(
        f"/api/v1/hypotheses/{h['id']}/decide",
        headers=inv,
        json={
            "target_status": "ACCEPTED",
            "rationale": "Stale version",
            "expected_version": h["version"],
        },
    )
    assert r_stale.status_code == 409

    # Valid transition: NEEDS_INFORMATION -> ACCEPTED
    r_acc = client.post(
        f"/api/v1/hypotheses/{h['id']}/decide",
        headers=inv,
        json={
            "target_status": "ACCEPTED",
            "rationale": "Corroborated with bank records",
            "expected_version": r1.json()["version"],
        },
    )
    assert r_acc.status_code == 200
    assert r_acc.json()["review_status"] == "ACCEPTED"

    # Invalid transition: ACCEPTED -> REJECTED -> 409 Conflict
    r_inv = client.post(
        f"/api/v1/hypotheses/{h['id']}/decide",
        headers=inv,
        json={
            "target_status": "REJECTED",
            "rationale": "Cannot reject accepted without superseding",
            "expected_version": r_acc.json()["version"],
        },
    )
    assert r_inv.status_code == 409

    # Missing source references cannot be ACCEPTED -> 422
    with SessionFactory() as db:
        empty_hyp = Hypothesis(
            case_id=case1["id"],
            hypothesis_code="H1_WILLFUL_SYNDICATE_MULE",
            subject_identifier="NO-EVIDENCE",
            title="Unsupported finding",
            proposed_explanation="No source evidence",
            source_evidence_ids=[],
            review_status="PROPOSED",
            rationale="Unsupported",
        )
        db.add(empty_hyp)
        db.commit()
        empty_id = empty_hyp.id

    r_missing = client.post(
        f"/api/v1/hypotheses/{empty_id}/decide",
        headers=inv,
        json={"target_status": "ACCEPTED", "rationale": "Attempt accept without evidence"},
    )
    assert r_missing.status_code == 422


def test_contradiction_gap_resolution_and_persistence_across_restart(p5_env):
    client, SessionFactory = p5_env
    inv = {"X-Dev-User-Id": DEV_INVESTIGATOR_ID}

    cases = client.get("/api/v1/cases", headers=inv).json()
    case1 = next(c for c in cases if c["case_number"] == "VY-1042")

    # Contradiction disposition
    contrs = client.get(f"/api/v1/cases/{case1['id']}/contradictions", headers=inv).json()
    assert len(contrs) >= 1
    c_res = client.post(
        f"/api/v1/contradictions/{contrs[0]['id']}/dispose",
        headers=inv,
        json={
            "disposition": "EXPLAINED",
            "reason": "Downstream POS settlement verified as regular grocery merchant.",
            "expected_version": contrs[0]["version"],
        },
    )
    assert c_res.status_code == 200
    assert c_res.json()["disposition"] == "EXPLAINED"

    # Evidence gap resolution
    gaps = client.get(f"/api/v1/cases/{case1['id']}/gaps", headers=inv).json()
    assert len(gaps) >= 1
    g_res = client.post(
        f"/api/v1/gaps/{gaps[0]['id']}/resolve",
        headers=inv,
        json={
            "new_status": "RESOLVED",
            "notes": "Forensic expert sign-off scheduled.",
            "expected_version": gaps[0]["version"],
        },
    )
    assert g_res.status_code == 200
    assert g_res.json()["review_status"] == "RESOLVED"
    assert len(g_res.json()["resolution_history"]) == 1

    # End-to-end: ingest -> worker -> accept hypothesis -> timeline -> report -> restart check
    ev1 = client.post(
        f"/api/v1/cases/{case1['id']}/evidence",
        headers=inv,
        json={
            "evidence_type": "bank_ledger",
            "title": "E-501: Corroborating Ledger",
            "raw_content": "Ledger match REF-0081 UTR20261218000501",
        },
    )
    assert ev1.status_code == 201
    with SessionFactory() as db:
        assert process_one_job(db, worker_id="w-p5").status == "COMPLETED"

    hyps = client.get(f"/api/v1/cases/{case1['id']}/hypotheses", headers=inv).json()
    proposed = next(h for h in hyps if h["review_status"] == "PROPOSED")
    acc = client.post(
        f"/api/v1/hypotheses/{proposed['id']}/decide",
        headers=inv,
        json={
            "target_status": "ACCEPTED",
            "rationale": "Confirmed by E-501 ledger.",
            "expected_version": proposed["version"],
        },
    )
    assert acc.status_code == 200

    # Timeline & Report reflect decision
    tl = client.get(f"/api/v1/cases/{case1['id']}/timeline", headers=inv).json()
    assert len(tl) >= 2
    rep = client.get(f"/api/v1/cases/{case1['id']}/report", headers=inv)
    assert rep.status_code == 200
    assert len(rep.json()["approved_findings"]) >= 1

    # Simulate restart via fresh DB session
    with SessionFactory() as fresh_db:
        persisted = fresh_db.get(Hypothesis, proposed["id"])
        assert persisted is not None
        assert persisted.review_status == "ACCEPTED"
