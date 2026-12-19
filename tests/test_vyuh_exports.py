import hashlib, io, json, zipfile
import pytest
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.entities import Case, CaseMembership, EvidenceExport, User
from app.core.config import Settings
from app.services.exporter import create_export
from tests.test_vyuh_correlation_profile import mk  # reuse builder


@pytest.fixture()
def world():
    eng = create_engine("sqlite+pysqlite:///:memory:"); Base.metadata.create_all(eng)
    with sessionmaker(bind=eng, expire_on_commit=False)() as db:
        u = User(username="a", full_name="A", role="investigator"); db.add(u); db.flush()
        c = Case(case_number="CC/1", title="Fake shop", created_by_id=u.id); db.add(c); db.flush()
        db.add(CaseMembership(case_id=c.id, user_id=u.id, case_role="lead_io"))
        mk(db, c, u, "telegram_bot", "t1", "Guaranteed 30% weekly profit, pay deposit to a@ybl நன்றி", "upi", "a@ybl")
        db.commit(); yield db, c, u


def test_all_formats_hash_and_manifest(world):
    db, c, u = world; S = Settings()
    pdf, rec, fn = create_export(db, S, c, u, "pdf")
    assert pdf[:4] == b"%PDF" and rec.sha256 == hashlib.sha256(pdf).hexdigest() and "/" not in fn
    xl, _, _ = create_export(db, S, c, u, "xlsx")
    wb = load_workbook(io.BytesIO(xl))
    assert {"Original Messages", "Indicators", "Evidence Manifest"} <= set(wb.sheetnames)
    assert "நன்றி" in str([r for r in wb["Original Messages"].iter_rows(values_only=True)])   # original text preserved
    z, _, _ = create_export(db, S, c, u, "csv_zip")
    zf = zipfile.ZipFile(io.BytesIO(z)); man = zf.read("MANIFEST_SHA256.csv").decode("utf-8-sig")
    assert hashlib.sha256(zf.read("indicators.csv")).hexdigest() in man
    js, _, _ = create_export(db, S, c, u, "json")
    d = json.loads(js)
    assert d["original_messages"][0]["evidence_sha256"] and d["exported_at"]
    assert db.query(EvidenceExport).count() == 4
