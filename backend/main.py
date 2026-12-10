import asyncio
import logging
import os
import time
from typing import List
from contextlib import asynccontextmanager
from dotenv import load_dotenv

# Ensure environment variables are loaded prior to component initialization
load_dotenv()

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.routers import auth, corpora, jobs, media, metadata, notebooks, search, system, users, videos
from app.lecture_outline.router import router as lecture_outline_router
from app.core.database import Base, engine, run_schema_migrations
from app.core.logging_config import setup_logging
from app.services.auth_service import bootstrap_auth
import app.models  # Ensure models are loaded for table creation

# Initialize centralized monitoring logger
logger = setup_logging()

# Create SQLite database tables if they do not exist
Base.metadata.create_all(bind=engine)
run_schema_migrations(engine)
bootstrap_auth()

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Preload heavy models: the search embedder before serving the first request, the
    OCR and ASR models in the background (uploads that arrive first wait for them)."""
    from app.pipeline.orchestrator import (
        default_orchestrator,
        fail_interrupted_jobs,
        preload_ingestion_models,
        preload_models,
    )

    try:
        bootstrap_auth()
    except Exception as exc:
        logger.warning(f"[Startup] Could not bootstrap auth state: {exc}")
    try:
        fail_interrupted_jobs()
    except Exception as exc:
        logger.warning(f"[Startup] Could not check for interrupted jobs: {exc}")
    try:
        await asyncio.to_thread(preload_models, default_orchestrator)
    except Exception as exc:  # never block startup; the embedder loads lazily / falls back
        logger.warning(f"[Startup] Model preload failed, will load on first use: {exc}")
    # Not awaited: search works while OCR/ASR load. Keep a reference so it is not collected.
    _app.state.ingestion_preload = asyncio.create_task(
        asyncio.to_thread(preload_ingestion_models, default_orchestrator)
    )
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Prompt-Guided Lecture Video Navigation API",
    version="1.0.0",
    description="API server for prompt-guided video retrieval and slide navigation"
)

# HTTP Request Process Monitoring Middleware
@app.middleware("http")
async def monitor_requests(request: Request, call_next):
    start_time = time.perf_counter()
    client_host = request.client.host if request.client else "unknown"
    method = request.method
    path = request.url.path

    logger.info(f"--> {method} {path} [client={client_host}]")

    try:
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.info(f"<-- {method} {path} {response.status_code} ({duration_ms:.2f}ms)")
        return response
    except Exception as exc:
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.error(f"<-- {method} {path} EXCEPTION after {duration_ms:.2f}ms: {exc}", exc_info=True)
        raise


DEFAULT_CORS_ORIGINS = "http://localhost:3000,http://localhost:5173"


def cors_origins() -> List[str]:
    """CORS_ORIGINS: comma-separated allowed browser origins ("*" allows any origin)."""
    raw = os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


_origins = cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    # Browsers reject credentialed requests to a wildcard origin; only allow them for
    # an explicit origin list since cookie-based auth requires credentials.
    allow_credentials="*" not in _origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers under /api/v1
app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(videos.router, prefix="/api/v1")
app.include_router(corpora.router, prefix="/api/v1")
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(search.router, prefix="/api/v1")
app.include_router(media.router, prefix="/api/v1")
app.include_router(metadata.router, prefix="/api/v1")
app.include_router(system.router, prefix="/api/v1")
app.include_router(notebooks.router, prefix="/api/v1")
app.include_router(lecture_outline_router, prefix="/api/v1")

@app.get("/")
def read_root():
    return {
        "status": "online",
        "service": "lecture-video-navigation-backend",
        "version": "1.0.0",
        "docs_url": "/docs"
    }

@app.get("/api/v1/health")
def health_check():
    return {"status": "healthy"}
