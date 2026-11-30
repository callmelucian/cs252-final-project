from sqlalchemy.orm import Session
from app.schemas.search import SearchRequest, SearchResponse


class SearchService:
    @staticmethod
    async def execute_search(db: Session, req: SearchRequest) -> SearchResponse:
        """Run the retrieval pipeline on the server's event loop.

        The orchestrator offloads its blocking steps (query embedding, index loading)
        to worker threads, and the Gemini verifier uses the SDK's async client.
        """
        from app.pipeline.orchestrator import default_orchestrator

        return await default_orchestrator.execute_search(db=db, req=req)
