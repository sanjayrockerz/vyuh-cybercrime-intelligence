"""Role-scoped access control with strict development vs production auth isolation."""

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models.entities import CaseMembership, User


def get_current_user(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    x_dev_user_id: str | None = Header(default=None, alias="X-Dev-User-Id"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> User:
    """Resolve the current user.

    In development mode (vyuh_env == 'development' and vyuh_dev_auth_enabled == True),
    accepts X-Dev-User-Id or falls back to vyuh_dev_default_user_id.
    In staging/production, dev headers and dev identities are strictly rejected (fail-closed).
    """
    if not settings.is_dev_auth_active:
        # Production auth is not wired to an IdP in Phase 1; fail closed.
        # Even if X-Dev-User-Id is supplied, it MUST be ignored in non-development.
        if authorization and authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Production IdP token verification is not configured in Phase 1.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required; development test identity is disabled outside development.",
        )

    target_user_id = (x_dev_user_id or settings.vyuh_dev_default_user_id).strip()
    user = db.get(User, target_user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unknown or inactive development test identity.",
        )
    return user


def require_case_access(
    db: Session,
    user: User,
    case_id: str,
    allowed_case_roles: set[str] | None = None,
) -> CaseMembership | None:
    """Verify the user has access to the given case and an allowed role."""
    if user.role == "admin":
        return None

    membership = db.scalar(
        select(CaseMembership).where(
            CaseMembership.case_id == case_id,
            CaseMembership.user_id == user.id,
        )
    )
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not assigned to this case.",
        )
    if allowed_case_roles and membership.case_role not in allowed_case_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{membership.case_role}' lacks permission for this operation.",
        )
    return membership
