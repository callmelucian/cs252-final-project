from sqlalchemy.orm import Session
from app.schemas.search import SearchRequest, SearchResponse


class SearchService:
    @staticmethod
    def execute_search(db: Session, req: SearchRequest) -> SearchResponse:
        import asyncio
        import concurrent.futures
        from app.pipeline.orchestrator import default_orchestrator

        # Run async execute_search from orchestrator
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            # If inside an existing running event loop (e.g. AnyIO worker)
            with concurrent.futures.ThreadPoolExecutor() as pool:
                result = pool.submit(asyncio.run, default_orchestrator.execute_search(db=db, req=req)).result()
                return result
        else:
            return asyncio.run(default_orchestrator.execute_search(db=db, req=req))
