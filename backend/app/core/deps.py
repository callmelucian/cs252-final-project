"""FastAPI dependencies for cookie-backed session resolution and role enforcement."""
from datetime import datetime, timezone
from typing import Optional
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    SESSION_COOKIE_NAME,
    allow_user_uploads,
    hash_session_token,
)
from app.models.db_models import SessionModel, UserModel


def _ensure_utc(dt: datetime) -> datetime:
    """SQLite stores naive timestamps; normalize them to UTC before comparison."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def resolve_session_user(db: Session, raw_token: Optional[str]) -> Optional[UserModel]:
    """Resolve the active UserModel for a raw session cookie token, or return None."""
    if not raw_token:
        return None
    token_hash = hash_session_token(raw_token)
    session = db.query(SessionModel).filter(SessionModel.id == token_hash).first()
    if session is None:
        return None

    now = datetime.now(timezone.utc)
    if _ensure_utc(session.expires_at) <= now:
        db.delete(session)
        db.commit()
        return None

    user = db.query(UserModel).filter(UserModel.id == session.user_id).first()
    if user is None or not user.is_active:
        db.delete(session)
        db.commit()
        return None
    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> Optional[UserModel]:
    """Return the authenticated UserModel if a valid session cookie is present, else None."""
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    return resolve_session_user(db, raw_token)


def get_current_user(user: Optional[UserModel] = Depends(get_optional_user)) -> UserModel:
    """Require an authenticated active user; otherwise raise 401 UNAUTHENTICATED."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "UNAUTHENTICATED",
                "message": "Authentication required. Please sign in to continue.",
            },
        )
    return user


def require_admin(user: UserModel = Depends(get_current_user)) -> UserModel:
    """Require an authenticated user with role='admin'."""
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ADMIN_REQUIRED",
                "message": "Administrator privileges are required for this action.",
            },
        )
    return user


def require_upload_permission(user: UserModel = Depends(get_current_user)) -> UserModel:
    """Allow uploads for admins always, and for regular users when ALLOW_USER_UPLOADS=1."""
    if user.role != "admin" and not allow_user_uploads():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "UPLOADS_RESTRICTED",
                "message": "Uploading videos is restricted to administrators.",
            },
        )
    return user
