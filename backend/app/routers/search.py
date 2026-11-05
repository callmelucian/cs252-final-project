from fastapi import APIRouter, status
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
def execute_search(req: SearchRequest):
    return SearchService.execute_search(req=req)
