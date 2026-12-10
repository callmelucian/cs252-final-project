"""Authentication endpoints (password login, self-registration, logout, current user, change password)."""
from typing import Optional
from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import SESSION_COOKIE_NAME, cookie_secure
from app.models.db_models import UserModel
from app.schemas.auth import (
    AuthConfigResponse,
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    RegisterRequest,
    UserResponse,
)
from app.services.auth_service import AuthService, user_to_response

router = APIRouter(prefix="/auth", tags=["Auth"])


def _set_session_cookie(response: Response, raw_token: str, max_age: Optional[int]) -> None:
    kwargs = {
        "key": SESSION_COOKIE_NAME,
        "value": raw_token,
        "httponly": True,
        "samesite": "lax",
        "secure": cookie_secure(),
        "path": "/api",
    }
    if max_age is not None:
        kwargs["max_age"] = max_age
    response.set_cookie(**kwargs)


@router.get(
    "/config",
    response_model=AuthConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Auth Feature Configuration",
    description="Returns public auth capability flags (whether self-registration and user uploads are enabled).",
)
def get_auth_config():
    return AuthService.get_config()


@router.post(
    "/login",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Sign In",
    description="Verify username/email + password and set an HttpOnly session cookie.",
)
def login(req: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    # Plain def: scrypt runs in FastAPI's worker threadpool instead of blocking the event loop.
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent")
    user_resp, raw_token, max_age = AuthService.login(
        db=db, req=req, client_ip=client_ip, user_agent=user_agent
    )
    _set_session_cookie(response, raw_token, max_age)
    return user_resp


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Account",
    description="Self-register a new standard user account when ALLOW_REGISTRATION=1.",
)
def register(req: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    user_agent = request.headers.get("user-agent")
    user_resp, raw_token, max_age = AuthService.register(db=db, req=req, user_agent=user_agent)
    _set_session_cookie(response, raw_token, max_age)
    return user_resp


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Sign Out",
    description="Revoke the active server-side session and clear the session cookie.",
)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    AuthService.logout(db=db, raw_token=raw_token)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/api")
    return None


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Current User",
    description="Return the signed-in user profile, or 401 when unauthenticated.",
)
def get_me(user: UserModel = Depends(get_current_user)):
    return user_to_response(user)


@router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change Password",
    description="Update the signed-in user's password and revoke all other active sessions.",
)
def change_password(
    req: ChangePasswordRequest,
    request: Request,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    AuthService.change_password(db=db, user=user, req=req, current_raw_token=raw_token)
    return None


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove Account",
    description="Permanently delete the signed-in user's account after verifying their password.",
)
def delete_my_account(
    req: DeleteAccountRequest,
    response: Response,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    AuthService.delete_account(db=db, user=user, req=req)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/api")
    return None
