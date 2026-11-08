from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.schemas.search import SearchRequest, SearchResponse
from app.services.search_service import SearchService

router = APIRouter(prefix="/search", tags=["Search"])

@router.post(
    "",
    response_model=SearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute Search Query",
    description="Query a single video or an entire corpus using natural language.",
)
def execute_search(req: SearchRequest, db: Session = Depends(get_db)):
    return SearchService.execute_search(db=db, req=req)
