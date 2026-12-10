"""Authentication, session lifecycle, startup bootstrap, and admin user management."""
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import (
    allow_registration,
    allow_user_uploads,
    derive_display_name,
    derive_initials,
    generate_bootstrap_password,
    generate_session_token,
    hash_password,
    hash_session_token,
    login_rate_limiter,
    normalize_username,
    session_remember_days,
    session_ttl_hours,
    verify_dummy_password,
    verify_password,
)
from app.models.db_models import (
    CorpusModel,
    NotebookModel,
    SessionModel,
    UserModel,
    VideoModel,
    generate_id,
)
from app.schemas.auth import (
    AdminUserCreateRequest,
    AdminUserItem,
    AdminUserListResponse,
    AdminUserUpdateRequest,
    AuthConfigResponse,
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)

logger = logging.getLogger("app.services.auth_service")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def user_to_response(user: UserModel) -> UserResponse:
    role = "admin" if user.role == "admin" else "user"
    return UserResponse(
        user_id=user.id,
        username=user.username,
        display_name=user.display_name,
        initials=derive_initials(user.display_name),
        role=role,
        is_active=bool(user.is_active),
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


def bootstrap_auth(db_factory: Callable[[], Session] = SessionLocal) -> Optional[str]:
    """
    Startup auth maintenance:
    1. Purge expired sessions.
    2. Seed the initial admin user when `users` is empty.
       Uses ADMIN_PASSWORD when set, otherwise generates a random 16-char password and logs it.
    3. Assign any legacy unowned videos, corpora, and notebooks (`owner_id IS NULL`) to the admin.
    """
    db = db_factory()
    generated_pw: Optional[str] = None
    try:
        # SQLite stores naive UTC timestamps; compare with naive utcnow.
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        db.query(SessionModel).filter(SessionModel.expires_at <= now_naive).delete(synchronize_session=False)

        if db.query(UserModel.id).first() is None:
            raw_admin_user = os.getenv("ADMIN_USERNAME", "admin") or "admin"
            username = normalize_username(raw_admin_user)
            env_password = (os.getenv("ADMIN_PASSWORD") or "").strip()
            if env_password:
                password = env_password
            else:
                password = generate_bootstrap_password()
                generated_pw = password
                logger.warning(
                    "\n"
                    "====================================================================\n"
                    "  [Auth Bootstrap] Created initial admin account:\n"
                    f"    Username : {username}\n"
                    f"    Password : {password}\n"
                    "  Save this password or set ADMIN_PASSWORD in .env on fresh setups.\n"
                    "===================================================================="
                )

            admin = UserModel(
                id=generate_id("usr"),
                username=username,
                display_name="Administrator",
                password_hash=hash_password(password),
                role="admin",
                is_active=True,
                created_at=_utc_now(),
            )
            db.add(admin)
            db.flush()

        earliest_admin = (
            db.query(UserModel)
            .filter(UserModel.role == "admin")
            .order_by(UserModel.created_at.asc(), UserModel.id.asc())
            .first()
        )
        if earliest_admin is not None:
            db.query(VideoModel).filter(VideoModel.owner_id.is_(None)).update(
                {VideoModel.owner_id: earliest_admin.id}, synchronize_session=False
            )
            db.query(CorpusModel).filter(CorpusModel.owner_id.is_(None)).update(
                {CorpusModel.owner_id: earliest_admin.id}, synchronize_session=False
            )
            db.query(NotebookModel).filter(NotebookModel.owner_id.is_(None)).update(
                {NotebookModel.owner_id: earliest_admin.id}, synchronize_session=False
            )

        db.commit()
        return generated_pw
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


class AuthService:
    @staticmethod
    def get_config() -> AuthConfigResponse:
        return AuthConfigResponse(
            allow_registration=allow_registration(),
            allow_user_uploads=allow_user_uploads(),
        )

    @staticmethod
    def create_session(
        db: Session,
        user: UserModel,
        remember_session: bool = False,
        user_agent: Optional[str] = None,
    ) -> Tuple[str, Optional[int]]:
        raw_token, token_hash = generate_session_token()
        now = _utc_now()
        if remember_session:
            days = session_remember_days()
            max_age = days * 24 * 60 * 60
            expires_at = now + timedelta(days=days)
        else:
            max_age = None
            expires_at = now + timedelta(hours=session_ttl_hours())

        session = SessionModel(
            id=token_hash,
            user_id=user.id,
            created_at=now,
            expires_at=expires_at,
            remember_session=bool(remember_session),
            user_agent=(user_agent or "")[:512] or None,
        )
        db.add(session)
        db.commit()
        return raw_token, max_age

    @staticmethod
    def login(
        db: Session,
        req: LoginRequest,
        client_ip: str = "unknown",
        user_agent: Optional[str] = None,
    ) -> Tuple[UserResponse, str, Optional[int]]:
        username = normalize_username(req.identifier)
        rate_key = (client_ip or "unknown", username)
        if not login_rate_limiter.check_allowed(rate_key):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "TOO_MANY_ATTEMPTS",
                    "message": "Too many failed sign-in attempts. Please wait a minute before trying again.",
                },
            )

        user = db.query(UserModel).filter(UserModel.username == username).first()
        if user is None:
            verify_dummy_password(req.password)
            login_rate_limiter.record_failure(rate_key)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_CREDENTIALS", "message": "Invalid username or password."},
            )

        if not verify_password(req.password, user.password_hash):
            login_rate_limiter.record_failure(rate_key)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_CREDENTIALS", "message": "Invalid username or password."},
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "ACCOUNT_DISABLED", "message": "This account has been disabled by an administrator."},
            )

        login_rate_limiter.clear(rate_key)
        user.last_login_at = _utc_now()
        db.commit()
        db.refresh(user)

        raw_token, max_age = AuthService.create_session(
            db, user, remember_session=req.remember_session, user_agent=user_agent
        )
        return user_to_response(user), raw_token, max_age

    @staticmethod
    def register(
        db: Session,
        req: RegisterRequest,
        user_agent: Optional[str] = None,
    ) -> Tuple[UserResponse, str, Optional[int]]:
        if not allow_registration():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "REGISTRATION_DISABLED",
                    "message": "Self-registration is currently disabled. Ask an administrator to create an account.",
                },
            )

        username = normalize_username(req.username)
        if db.query(UserModel.id).filter(UserModel.username == username).first() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "USERNAME_TAKEN", "message": f"An account with '{username}' already exists."},
            )

        display_name = req.display_name or derive_display_name(username)
        now = _utc_now()
        user = UserModel(
            id=generate_id("usr"),
            username=username,
            display_name=display_name,
            password_hash=hash_password(req.password),
            role="user",
            is_active=True,
            created_at=now,
            last_login_at=now,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        raw_token, max_age = AuthService.create_session(
            db, user, remember_session=req.remember_session, user_agent=user_agent
        )
        return user_to_response(user), raw_token, max_age

    @staticmethod
    def logout(db: Session, raw_token: Optional[str]) -> None:
        if not raw_token:
            return
        token_hash = hash_session_token(raw_token)
        db.query(SessionModel).filter(SessionModel.id == token_hash).delete(synchronize_session=False)
        db.commit()

    @staticmethod
    def change_password(
        db: Session,
        user: UserModel,
        req: ChangePasswordRequest,
        current_raw_token: Optional[str] = None,
    ) -> None:
        if not verify_password(req.current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_CURRENT_PASSWORD", "message": "Current password is incorrect."},
            )

        user.password_hash = hash_password(req.new_password)
        other_sessions = db.query(SessionModel).filter(SessionModel.user_id == user.id)
        if current_raw_token:
            other_sessions = other_sessions.filter(SessionModel.id != hash_session_token(current_raw_token))
        other_sessions.delete(synchronize_session=False)
        db.commit()

    @staticmethod
    def delete_account(
        db: Session,
        user: UserModel,
        req: DeleteAccountRequest,
    ) -> None:
        if not verify_password(req.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_CURRENT_PASSWORD", "message": "Password is incorrect."},
            )

        if user.role == "admin":
            other_admin = (
                db.query(UserModel.id)
                .filter(
                    UserModel.role == "admin",
                    UserModel.is_active.is_(True),
                    UserModel.id != user.id,
                )
                .first()
            )
            if other_admin is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={
                        "code": "CANNOT_DELETE_LAST_ADMIN",
                        "message": "You cannot remove the last active administrator account.",
                    },
                )

        db.query(SessionModel).filter(SessionModel.user_id == user.id).delete(synchronize_session=False)
        db.query(NotebookModel).filter(NotebookModel.owner_id == user.id).delete(synchronize_session=False)
        db.query(VideoModel).filter(VideoModel.owner_id == user.id).update(
            {VideoModel.owner_id: None}, synchronize_session=False
        )
        db.query(CorpusModel).filter(CorpusModel.owner_id == user.id).update(
            {CorpusModel.owner_id: None}, synchronize_session=False
        )
        db.delete(user)
        db.commit()


class AdminUserService:
    @staticmethod
    def _admin_item(user: UserModel, video_count: int) -> AdminUserItem:
        return AdminUserItem(**user_to_response(user).model_dump(), video_count=video_count)

    @staticmethod
    def list_users(db: Session) -> AdminUserListResponse:
        counts = dict(
            db.query(VideoModel.owner_id, func.count(VideoModel.id))
            .filter(VideoModel.owner_id.isnot(None))
            .group_by(VideoModel.owner_id)
            .all()
        )
        users = db.query(UserModel).order_by(UserModel.created_at.asc(), UserModel.id.asc()).all()
        items = [AdminUserService._admin_item(u, counts.get(u.id, 0)) for u in users]
        return AdminUserListResponse(total=len(items), items=items)

    @staticmethod
    def create_user(db: Session, req: AdminUserCreateRequest) -> AdminUserItem:
        username = normalize_username(req.username)
        if db.query(UserModel.id).filter(UserModel.username == username).first() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "USERNAME_TAKEN", "message": f"An account with '{username}' already exists."},
            )
        user = UserModel(
            id=generate_id("usr"),
            username=username,
            display_name=req.display_name or derive_display_name(username),
            password_hash=hash_password(req.password),
            role=req.role,
            is_active=True,
            created_at=_utc_now(),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return AdminUserService._admin_item(user, 0)

    @staticmethod
    def update_user(
        db: Session,
        admin_user: UserModel,
        target_user_id: str,
        req: AdminUserUpdateRequest,
    ) -> AdminUserItem:
        target = db.query(UserModel).filter(UserModel.id == target_user_id).first()
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "message": f"User '{target_user_id}' not found."},
            )

        if target.id == admin_user.id:
            if req.is_active is False:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"code": "CANNOT_DISABLE_SELF", "message": "You cannot disable your own account."},
                )
            if req.role is not None and req.role != "admin":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail={"code": "CANNOT_DEMOTE_SELF", "message": "You cannot demote your own admin role."},
                )

        revoke_sessions = False
        if req.display_name is not None:
            target.display_name = req.display_name
        if req.role is not None:
            target.role = req.role
        if req.is_active is not None:
            target.is_active = req.is_active
            if not req.is_active:
                revoke_sessions = True
        if req.new_password is not None:
            target.password_hash = hash_password(req.new_password)
            revoke_sessions = True

        if revoke_sessions:
            db.query(SessionModel).filter(SessionModel.user_id == target.id).delete(synchronize_session=False)

        db.commit()
        db.refresh(target)
        v_count = db.query(VideoModel.id).filter(VideoModel.owner_id == target.id).count()
        return AdminUserService._admin_item(target, v_count)

    @staticmethod
    def delete_user(db: Session, admin_user: UserModel, target_user_id: str) -> None:
        target = db.query(UserModel).filter(UserModel.id == target_user_id).first()
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "message": f"User '{target_user_id}' not found."},
            )
        if target.id == admin_user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "CANNOT_DELETE_SELF", "message": "You cannot delete your own account."},
            )
        db.delete(target)
        db.commit()
