from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.db_models import UserModel
from app.schemas.search import SearchRequest, SearchResponse
from app.services.search_service import SearchService

router = APIRouter(prefix="/search", tags=["Search"])

@router.post(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute Search Query",
    description="Query one video, several videos (target.type \"videos\") or a corpus using natural language.",
)
async def execute_search(
    req: SearchRequest,
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await SearchService.execute_search(db=db, req=req, user=user)
