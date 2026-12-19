from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_case_access
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.entities import Case, EvidenceExport, User
from app.services.exporter import RENDERERS, create_export

router = APIRouter(prefix="/api/v1/cases", tags=["exports"])


@router.post("/{case_id}/exports/{fmt}")
def export_case(case_id: str, fmt: str, db: Session = Depends(get_db), user: User = Depends(get_current_user),
                settings: Settings = Depends(get_settings)):
    """fmt: pdf | xlsx | csv_zip | json. The SHA-256 of the exact bytes is returned in a header and stored."""
    if fmt not in RENDERERS:
        raise HTTPException(422, f"fmt must be one of {sorted(RENDERERS)}")
    require_case_access(db, user, case_id, allowed_case_roles={"lead_io", "investigator"})
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(404, "Case not found.")
    data, rec, filename = create_export(db, settings, case, user, fmt)
    return Response(content=data, media_type=RENDERERS[fmt][1], headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Content-SHA256": rec.sha256, "X-Export-Time": rec.exported_at.isoformat(), "X-Export-Id": rec.id,
        "Access-Control-Expose-Headers": "X-Content-SHA256, X-Export-Time, X-Export-Id, Content-Disposition"})


@router.get("/{case_id}/exports")
def list_exports(case_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_case_access(db, user, case_id, allowed_case_roles={"lead_io", "investigator", "viewer"})
    rows = db.scalars(select(EvidenceExport).where(EvidenceExport.case_id == case_id).order_by(EvidenceExport.exported_at.desc()))
    return [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows]
