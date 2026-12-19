from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_case_access
from app.db.session import get_db
from app.models.entities import Conversation, User
from app.services.profiling import build_profile

router = APIRouter(prefix="/api/v1", tags=["profiles"])
ROLES = {"lead_io", "investigator"}


@router.get("/conversations/{conversation_id}/profile")
def conversation_profile(conversation_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise HTTPException(404, "Conversation not found.")
    require_case_access(db, user, conv.case_id, allowed_case_roles=ROLES | {"viewer"})
    return build_profile(db, conv)


@router.get("/cases/{case_id}/profiles")
def case_profiles(case_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_case_access(db, user, case_id, allowed_case_roles=ROLES | {"viewer"})
    return [build_profile(db, c) for c in db.scalars(select(Conversation).where(Conversation.case_id == case_id))]
