"""Investigator controls: approve-before-engage, scope, pause/resume/stop, manual takeover. All audited."""
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_case_access
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.entities import AuditEvent, Conversation, Engagement, User
from app.services.conversation_agent import dispatch

router = APIRouter(prefix="/api/v1/engagements", tags=["engagements"])
ROLES = {"lead_io", "investigator"}


class ConversationCreate(BaseModel):
    case_id: str
    provider: str = Field(..., pattern="^(telegram_bot|whatsapp_cloud)$")
    external_thread_id: str = Field(..., min_length=1, max_length=128)   # chat id / phone number (digits, intl format)
    participant_label: str = Field(..., min_length=1, max_length=128)
    consent_opt_in: bool = False   # must be True: investigator confirms the contact is authorized/consenting


class EngagementCreate(BaseModel):
    case_id: str
    conversation_id: str
    objective: str = Field(..., min_length=5, max_length=1000)
    persona: str = Field("An interested, cautious ordinary customer.", max_length=500)
    allowed_topics: list[str] = []
    max_autonomous_replies: int = Field(10, ge=1, le=50)


class ScopeUpdate(BaseModel):
    objective: Optional[str] = Field(None, min_length=5, max_length=1000)
    persona: Optional[str] = Field(None, max_length=500)
    allowed_topics: Optional[list[str]] = None
    max_autonomous_replies: Optional[int] = Field(None, ge=1, le=50)


class Reason(BaseModel):
    reason: str = Field("", max_length=500)


class ManualMessage(BaseModel):
    body_text: str = Field(..., min_length=1, max_length=1000)


def _get(db, user, eng_id, roles=ROLES) -> Engagement:
    eng = db.get(Engagement, eng_id)
    if eng is None:
        raise HTTPException(404, "Engagement not found.")
    require_case_access(db, user, eng.case_id, allowed_case_roles=roles)
    return eng


def _log(db, eng, user, action, **details):
    db.add(AuditEvent(case_id=eng.case_id, actor_id=user.id, action=action, resource_type="engagement",
                      resource_id=eng.id, details=details))


def _view(e: Engagement) -> dict:
    return {c.name: getattr(e, c.name) for c in e.__table__.columns}


def _move(db, user, eng, allowed_from: set[str], to: str, reason: str, action: str):
    if eng.status not in allowed_from:
        raise HTTPException(409, f"Cannot {action} an engagement in status '{eng.status}'.")
    prev, eng.status, eng.status_reason = eng.status, to, reason or None
    _log(db, eng, user, f"engagement_{action}", from_status=prev, to_status=to, reason=reason)
    db.commit()
    return _view(eng)


@router.post("")
def create(req: EngagementCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_case_access(db, user, req.case_id, allowed_case_roles=ROLES)
    conv = db.get(Conversation, req.conversation_id)
    if conv is None or conv.case_id != req.case_id:
        raise HTTPException(404, "Conversation not found on this case.")
    if not conv.consent_opt_in:
        raise HTTPException(409, "Conversation has no recorded authorization (consent_opt_in).")
    if db.scalar(select(Engagement.id).where(Engagement.conversation_id == conv.id)):
        raise HTTPException(409, "Engagement already exists for this conversation.")
    eng = Engagement(case_id=req.case_id, conversation_id=conv.id, objective=req.objective, persona=req.persona,
                     allowed_topics=req.allowed_topics, max_autonomous_replies=req.max_autonomous_replies,
                     status="pending_approval", created_by_id=user.id)
    db.add(eng); db.flush()
    _log(db, eng, user, "engagement_created", objective=req.objective, max_replies=req.max_autonomous_replies)
    db.commit()
    return _view(eng)


@router.get("")
def list_engagements(case_id: str, status: Optional[str] = None, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    require_case_access(db, user, case_id, allowed_case_roles=ROLES)
    q = select(Engagement).where(Engagement.case_id == case_id)
    if status:
        q = q.where(Engagement.status == status)
    return [_view(e) for e in db.scalars(q.order_by(Engagement.created_at.desc()))]


@router.post("/{eng_id}/approve")
def approve(eng_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    eng = _get(db, user, eng_id, roles={"lead_io"})            # only the lead investigator authorizes
    if eng.status not in {"pending_approval", "escalated"}:
        raise HTTPException(409, f"Cannot approve an engagement in status '{eng.status}'.")
    eng.approved_by_id, eng.approved_at = user.id, datetime.now(timezone.utc)
    return _move(db, user, eng, {"pending_approval", "escalated"}, "active", "", "approved")


@router.patch("/{eng_id}/scope")
def change_scope(eng_id: str, req: ScopeUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Any scope change withdraws approval: fresh authorization is required."""
    eng = _get(db, user, eng_id)
    if eng.status == "stopped":
        raise HTTPException(409, "Engagement is stopped.")
    changes = req.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(eng, k, v)
    eng.status, eng.status_reason, eng.approved_by_id, eng.approved_at = \
        "pending_approval", "Scope changed; fresh approval required.", None, None
    _log(db, eng, user, "engagement_scope_changed", changes=changes)
    db.commit()
    return _view(eng)


@router.post("/{eng_id}/pause")
def pause(eng_id: str, req: Reason = Reason(), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _move(db, user, _get(db, user, eng_id), {"active", "escalated"}, "paused", req.reason, "paused")


@router.post("/{eng_id}/resume")
def resume(eng_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    eng = _get(db, user, eng_id)
    if not eng.approved_by_id:
        raise HTTPException(409, "Not approved; use approve.")
    return _move(db, user, eng, {"paused", "escalated"}, "active", "", "resumed")


@router.post("/{eng_id}/stop")
def stop(eng_id: str, req: Reason = Reason(), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Kill switch: terminal."""
    return _move(db, user, _get(db, user, eng_id),
                 {"pending_approval", "active", "paused", "manual", "escalated"}, "stopped", req.reason, "stopped")


@router.post("/{eng_id}/takeover")
def takeover(eng_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    eng = _get(db, user, eng_id)
    eng.takeover_by_id = user.id
    return _move(db, user, eng, {"active", "paused", "escalated"}, "manual", "", "takeover")


@router.post("/{eng_id}/manual-message")
def manual_message(eng_id: str, req: ManualMessage, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user), settings: Settings = Depends(get_settings)):
    eng = _get(db, user, eng_id)
    if eng.status != "manual" or eng.takeover_by_id != user.id:
        raise HTTPException(409, "Take over the conversation first.")
    conv = db.get(Conversation, eng.conversation_id)
    ok, err = dispatch(db, settings, conv, req.body_text, f"manual-{uuid4()}")
    _log(db, eng, user, "investigator_message_sent", ok=ok, error=err)
    db.commit()
    if not ok:
        raise HTTPException(502, f"Delivery failed: {err}")
    return {"sent": True}


@router.post("/{eng_id}/release")
def release(eng_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """End manual mode; AI stays paused until someone explicitly resumes it."""
    eng = _get(db, user, eng_id)
    eng.takeover_by_id = None
    return _move(db, user, eng, {"manual"}, "paused", "Manual takeover released.", "released")


conv_router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@conv_router.post("", status_code=201)
def register_conversation(req: ConversationCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Register an authorized account/thread. Webhooks ignore any sender not registered here."""
    require_case_access(db, user, req.case_id, allowed_case_roles=ROLES)
    if db.scalar(select(Conversation.id).where(Conversation.provider == req.provider,
                                               Conversation.external_thread_id == req.external_thread_id,
                                               Conversation.case_id == req.case_id)):
        raise HTTPException(409, "Conversation already registered.")
    conv = Conversation(case_id=req.case_id, provider=req.provider, external_thread_id=req.external_thread_id,
                        participant_label=req.participant_label, consent_opt_in=req.consent_opt_in)
    db.add(conv); db.flush()
    db.add(AuditEvent(case_id=req.case_id, actor_id=user.id, action="conversation_registered",
                      resource_type="conversation", resource_id=conv.id,
                      details={"provider": req.provider, "consent_opt_in": req.consent_opt_in}))
    db.commit()
    return {"id": conv.id, "case_id": conv.case_id, "provider": conv.provider, "status": conv.status}
