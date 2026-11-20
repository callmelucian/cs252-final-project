import logging
import time
from dotenv import load_dotenv

# Ensure environment variables are loaded prior to component initialization
load_dotenv()

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.routers import videos, corpora, jobs, search, media, metadata
from app.core.database import Base, engine, run_schema_migrations
from app.core.logging_config import setup_logging
import app.models  # Ensure models are loaded for table creation

# Initialize centralized monitoring logger
logger = setup_logging()

# Create SQLite database tables if they do not exist
Base.metadata.create_all(bind=engine)
run_schema_migrations(engine)

app = FastAPI(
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


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API Routers under /api/v1
app.include_router(videos.router, prefix="/api/v1")
app.include_router(corpora.router, prefix="/api/v1")
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(search.router, prefix="/api/v1")
app.include_router(media.router, prefix="/api/v1")
app.include_router(metadata.router, prefix="/api/v1")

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
