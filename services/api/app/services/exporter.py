"""Investigation report + structured exports (PDF, XLSX, CSV bundle, JSON) with SHA-256 manifest.

Original records (messages, evidence digests) are kept in sections/sheets separate from
AI-generated analysis, which is always labelled unverified."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.entities import (AuditEvent, Case, Conversation, EvidenceExport, EvidenceRecord, Message,
                                 Observation, Relationship, ReviewDecision, User)
from app.services.profiling import build_profile

AI_ACTIONS = ("agent_decision", "engagement_", "investigator_message_sent", "inbound_webhook_ingested")


def _iso(d) -> str:
    return d.isoformat() if d else ""


def build_dataset(db: Session, case: Case, exported_at: datetime) -> dict:
    convs = db.scalars(select(Conversation).where(Conversation.case_id == case.id)).all()
    msgs = db.scalars(select(Message).where(Message.conversation_id.in_([c.id for c in convs]))
                      .order_by(Message.occurred_at)).all() if convs else []
    evs = db.scalars(select(EvidenceRecord).where(EvidenceRecord.case_id == case.id)).all()
    ev_by_msg = {e.source_message_id: e for e in evs if e.source_message_id}
    conv_by_id = {c.id: c for c in convs}
    obs = db.scalars(select(Observation).where(Observation.case_id == case.id,
                                               Observation.indicator_type.is_not(None))).all()
    rels = db.scalars(select(Relationship).where(Relationship.case_id == case.id)).all()
    decisions = {d.target_id: d for d in db.scalars(select(ReviewDecision).where(
        ReviewDecision.case_id == case.id, ReviewDecision.target_type == "relationship"))}
    audits = [a for a in db.scalars(select(AuditEvent).where(AuditEvent.case_id == case.id)
                                    .order_by(AuditEvent.created_at) if hasattr(AuditEvent, "created_at")
                                    else select(AuditEvent).where(AuditEvent.case_id == case.id))
              if a.action.startswith(AI_ACTIONS)]
    return {
        "exported_at": _iso(exported_at),
        "case": {"case_number": case.case_number, "title": case.title, "category": case.scam_category,
                 "status": case.status, "unit": case.jurisdiction_unit, "summary": case.summary},
        "conversations": [{"id": c.id, "platform": c.provider, "account": c.external_thread_id,
                           "label": c.participant_label, "status": c.status} for c in convs],
        "original_messages": [{
            "conversation_id": m.conversation_id, "platform": m.provider,
            "account": conv_by_id[m.conversation_id].external_thread_id, "message_id": m.provider_message_id,
            "direction": m.direction, "timestamp": _iso(m.occurred_at), "text": m.body_text,
            "delivery_status": m.delivery_status, "error_code": m.error_code or "",
            "evidence_id": ev_by_msg[m.id].id if m.id in ev_by_msg else "",
            "evidence_sha256": ev_by_msg[m.id].sha256_digest if m.id in ev_by_msg else ""} for m in msgs],
        "indicators": [{"type": o.indicator_type, "value": o.normalized_value or o.indicator_value,
                        "classification": o.observation_category, "evidence_id": o.evidence_record_id,
                        "source_span": o.source_span_text or "", "confidence": o.confidence} for o in obs],
        "relationships": [{"level": "exact" if r.relation_type == "shared_reference" else "weak",
                           "from": r.from_entity, "to": r.to_entity,
                           "human_verification": (decisions[r.id].decision if r.id in decisions else "pending"),
                           "evidence_ids": ",".join(r.supporting_evidence_ids),
                           "alternative_explanations": " | ".join(r.alternative_explanations)} for r in rels],
        "profiles": [build_profile(db, c) for c in convs],
        "ai_and_investigator_actions": [{"time": _iso(getattr(a, "created_at", None)), "actor": a.actor_id or "AI/system",
                                         "action": a.action, "details": a.details} for a in audits],
        "evidence_manifest": [{"evidence_id": e.id, "title": e.title, "sha256": e.sha256_digest,
                               "observed_at": _iso(e.observed_at)} for e in evs],
    }


# ---------------- renderers ----------------
def render_json(ds: dict) -> bytes:
    return json.dumps(ds, ensure_ascii=False, indent=2, default=str).encode("utf-8")


def _rows(ds, key):
    rows = ds[key]
    return rows


def render_xlsx(ds: dict) -> bytes:
    from openpyxl import Workbook
    wb = Workbook(); wb.remove(wb.active)

    def sheet(name, rows, cols=None):
        ws = wb.create_sheet(name[:31])
        cols = cols or (list(rows[0].keys()) if rows else ["(empty)"])
        ws.append(cols)
        for r in rows:
            ws.append([json.dumps(r.get(c), ensure_ascii=False, default=str) if isinstance(r.get(c), (dict, list))
                       else r.get(c) for c in cols])
    sheet("Case", [{"field": k, "value": v} for k, v in ds["case"].items()] + [{"field": "exported_at", "value": ds["exported_at"]}])
    sheet("Original Messages", ds["original_messages"])
    sheet("Indicators", ds["indicators"])
    sheet("Correlations (AI)", ds["relationships"])
    sheet("Profiles (AI)", [{"platform": p["platform"], "account": p["account_identifier"],
                             "fraud_types": ", ".join(f["category"] for f in p["possible_fraud_types"]),
                             "contacts": json.dumps(p["contact_identifiers"], ensure_ascii=False, default=str),
                             "financial": json.dumps(p["financial_identifiers"], ensure_ascii=False, default=str),
                             "verification": p["verification_status"]} for p in ds["profiles"]])
    sheet("AI & Investigator Actions", ds["ai_and_investigator_actions"])
    sheet("Evidence Manifest", ds["evidence_manifest"])
    out = io.BytesIO(); wb.save(out); return out.getvalue()


def render_csv_zip(ds: dict) -> bytes:
    files, manifest = {}, []
    for name in ("original_messages", "indicators", "relationships", "evidence_manifest"):
        buf = io.StringIO(); rows = ds[name]
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()) if rows else ["empty"]); w.writeheader()
        for r in rows:
            w.writerow(r)
        files[f"{name}.csv"] = buf.getvalue().encode("utf-8-sig")
    for fn, data in files.items():
        manifest.append({"file": fn, "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data),
                         "exported_at": ds["exported_at"]})
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=["file", "sha256", "size_bytes", "exported_at"])
    w.writeheader(); w.writerows(manifest)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for fn, data in files.items():
            z.writestr(fn, data)
        z.writestr("MANIFEST_SHA256.csv", buf.getvalue().encode("utf-8-sig"))
    return out.getvalue()


def render_pdf(ds: dict, settings: Settings | None = None) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    font = "Helvetica"
    if settings and settings.pdf_font_path:
        pdfmetrics.registerFont(TTFont("VyuhFont", settings.pdf_font_path)); font = "VyuhFont"
    ss = getSampleStyleSheet()
    body = ss["BodyText"].clone("b", fontName=font, fontSize=9, leading=12)
    small = ss["BodyText"].clone("s", fontName=font, fontSize=7.5, leading=9.5)
    h1, h2 = ss["Title"].clone("h1", fontName=font), ss["Heading2"].clone("h2", fontName=font)
    P = lambda t, st=body: Paragraph(escape(str(t)), st)

    def table(header, rows, widths):
        data = [[P(h, small) for h in header]] + [[P(c, small) for c in r] for r in rows] if rows else [[P("None", small)]]
        t = Table(data, colWidths=[w * mm for w in widths] if rows else None, repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    c = ds["case"]; el = [P(f"Investigation Report: {c['case_number']}", h1),
                          P(f"{c['title']} | {c['category']} | status {c['status']} | {c['unit']}"),
                          P(f"Exported {ds['exported_at']}. AI-generated sections are leads pending investigator verification; "
                            "original records appear only in section 4.", small), Spacer(1, 6)]
    el += [P("1. Platforms and accounts", h2),
           table(["Platform", "Account", "Status"], [[x["platform"], x["account"], x["status"]] for x in ds["conversations"]], [50, 80, 40])]
    el += [P("2. Extracted identifiers", h2),
           table(["Type", "Value", "Class", "Evidence"], [[i["type"], i["value"], i["classification"], i["evidence_id"][:8]] for i in ds["indicators"]], [25, 70, 40, 35])]
    el += [P("3. Correlated accounts (AI-suggested, not merged)", h2),
           table(["Level", "From", "To", "Review"], [[r["level"], r["from"], r["to"], r["human_verification"]] for r in ds["relationships"]], [20, 55, 65, 30])]
    el += [P("4. Original conversation record (verbatim)", h2),
           table(["Time", "Dir", "Account", "Text", "Evidence SHA-256"],
                 [[m["timestamp"][:19], m["direction"], m["account"], m["text"], (m["evidence_sha256"] or "")[:16]] for m in ds["original_messages"]],
                 [33, 19, 22, 68, 28])]
    el += [P("5. Suggested fraud classification and profile (AI, unverified)", h2)]
    for p in ds["profiles"]:
        el.append(P(f"{p['platform']} {p['account_identifier']}: " +
                    ("; ".join(f"{f['category']} ({f['supporting_messages']} msg)" for f in p["possible_fraud_types"]) or "no pattern detected")
                    + f" | verification: {p['verification_status']}"))
        for u in p["unresolved"] + [f"Contradiction: {x['summary']}" for x in p["contradictions"]]:
            el.append(P(f"- Unverified: {u}", small))
    el += [P("6. AI and investigator actions", h2),
           table(["Time", "Actor", "Action"], [[a["time"][:19], a["actor"], a["action"]] for a in ds["ai_and_investigator_actions"]], [40, 50, 80])]
    el += [P("7. Recommended follow-up", h2),
           P("Verify exact identifier matches with the payment provider or telecom operator through lawful process; "
             "decide each pending account link; review unverified claims before relying on them.")]
    el += [P("8. Evidence manifest", h2),
           table(["Evidence", "SHA-256"], [[e["title"][:50], e["sha256"]] for e in ds["evidence_manifest"]], [60, 110])]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
                      title=f"Report {c['case_number']}").build(el)
    return out.getvalue()


RENDERERS = {"pdf": ("pdf", "application/pdf"), "xlsx": ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
             "csv_zip": ("zip", "application/zip"), "json": ("json", "application/json")}


def create_export(db: Session, settings: Settings, case: Case, user: User, fmt: str) -> tuple[bytes, EvidenceExport, str]:
    if fmt not in RENDERERS:
        raise ValueError(f"Unsupported format {fmt}")
    now = datetime.now(timezone.utc)
    ds = build_dataset(db, case, now)
    data = {"pdf": lambda: render_pdf(ds, settings), "xlsx": lambda: render_xlsx(ds),
            "csv_zip": lambda: render_csv_zip(ds), "json": lambda: render_json(ds)}[fmt]()
    ext, _ = RENDERERS[fmt]
    filename = f"{case.case_number}_{fmt}_{now.strftime('%Y%m%dT%H%M%SZ')}.{ext}".replace("/", "-")
    rec = EvidenceExport(case_id=case.id, export_format=fmt, filename=filename, sha256=hashlib.sha256(data).hexdigest(),
                         size_bytes=len(data), exported_by_id=user.id, exported_at=now)
    db.add(rec); db.flush()   # assigns rec.id for the audit trail
    db.add(AuditEvent(case_id=case.id, actor_id=user.id, action="evidence_exported", resource_type="export",
                      resource_id=rec.id, details={"format": fmt, "filename": filename, "sha256": rec.sha256}))
    db.commit()
    return data, rec, filename
