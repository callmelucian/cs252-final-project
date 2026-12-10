from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.db_models import UserModel
from app.services.access_service import get_video_for_edit, get_video_for_view

from .schemas import OutlineEdit, OutlineState
from .service import edit_outline, get_outline, start_outline

router = APIRouter(prefix="/videos/{video_id}/outline", tags=["Lecture outline"])


@router.get("", response_model=OutlineState)
def read_outline(
    video_id: str,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutlineState:
    get_video_for_view(db, video_id, user)
    return get_outline(db, video_id)


@router.post("", response_model=OutlineState, status_code=status.HTTP_202_ACCEPTED)
def request_outline(
    video_id: str,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutlineState:
    get_video_for_edit(db, video_id, user)
    return start_outline(db, video_id)


@router.patch("", response_model=OutlineState)
def update_outline(
    video_id: str,
    edit: OutlineEdit,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OutlineState:
    get_video_for_edit(db, video_id, user)
    return edit_outline(db, video_id, edit)
