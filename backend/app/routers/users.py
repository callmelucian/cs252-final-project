"""Admin-only user management endpoints."""
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.db_models import UserModel
from app.schemas.auth import (
    AdminUserCreateRequest,
    AdminUserItem,
    AdminUserListResponse,
    AdminUserUpdateRequest,
)
from app.services.auth_service import AdminUserService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "",
    response_model=AdminUserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Users (Admin)",
)
def list_users(
    _admin: UserModel = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return AdminUserService.list_users(db=db)


@router.post(
    "",
    response_model=AdminUserItem,
    status_code=status.HTTP_201_CREATED,
    summary="Create User (Admin)",
)
def create_user(
    req: AdminUserCreateRequest,
    _admin: UserModel = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return AdminUserService.create_user(db=db, req=req)


@router.patch(
    "/{user_id}",
    response_model=AdminUserItem,
    status_code=status.HTTP_200_OK,
    summary="Update User (Admin)",
)
def update_user(
    user_id: str,
    req: AdminUserUpdateRequest,
    admin: UserModel = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return AdminUserService.update_user(db=db, admin_user=admin, target_user_id=user_id, req=req)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete User (Admin)",
)
def delete_user(
    user_id: str,
    admin: UserModel = Depends(require_admin),
    db: Session = Depends(get_db),
):
    AdminUserService.delete_user(db=db, admin_user=admin, target_user_id=user_id)
    return None
