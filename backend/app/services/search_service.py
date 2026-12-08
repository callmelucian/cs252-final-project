from typing import Optional
from sqlalchemy.orm import Session
from app.models.db_models import UserModel
from app.schemas.search import SearchRequest, SearchResponse
from app.services.access_service import accessible_video_ids


class SearchService:
    @staticmethod
    async def execute_search(
        db: Session,
        req: SearchRequest,
        user: Optional[UserModel] = None,
    ) -> SearchResponse:
        """Run the retrieval pipeline on the server's event loop.

        The orchestrator offloads its blocking steps (query embedding, index loading)
        to worker threads, and the Gemini verifier uses the SDK's async client.
        """
        from app.pipeline.orchestrator import default_orchestrator

        allowed_ids = accessible_video_ids(db, user)
        return await default_orchestrator.execute_search(db=db, req=req, allowed_video_ids=allowed_ids)
