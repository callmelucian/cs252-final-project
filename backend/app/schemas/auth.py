"""Pydantic schemas for password authentication, sessions, and admin user management."""
from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

UserRole = Literal["user", "admin"]


def _clean_username(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned:
        raise ValueError("username must not be empty")
    if any(ch.isspace() for ch in cleaned):
        raise ValueError("username must not contain whitespace")
    return cleaned


def _clean_display_name(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned or None


class AuthConfigResponse(BaseModel):
    allow_registration: bool
    allow_user_uploads: bool


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=1, max_length=256)
    remember_session: bool = False


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=128)
    password: str = Field(..., min_length=8, max_length=128)
    display_name: Optional[str] = Field(None, max_length=255)
    remember_session: bool = False

    _username = field_validator("username")(_clean_username)
    _display_name = field_validator("display_name")(_clean_display_name)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)


class DeleteAccountRequest(BaseModel):
    password: str = Field(..., min_length=1, max_length=256)


class UserResponse(BaseModel):
    user_id: str
    username: str
    display_name: str
    initials: str
    role: UserRole
    is_active: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None


class AdminUserItem(UserResponse):
    video_count: int = 0


class AdminUserListResponse(BaseModel):
    total: int
    items: List[AdminUserItem]


class AdminUserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=128)
    password: str = Field(..., min_length=8, max_length=128)
    display_name: Optional[str] = Field(None, max_length=255)
    role: UserRole = "user"

    _username = field_validator("username")(_clean_username)
    _display_name = field_validator("display_name")(_clean_display_name)


class AdminUserUpdateRequest(BaseModel):
    display_name: Optional[str] = Field(None, max_length=255)
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None
    new_password: Optional[str] = Field(None, min_length=8, max_length=128)

    _display_name = field_validator("display_name")(_clean_display_name)
