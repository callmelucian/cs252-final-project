from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import videos, corpora, jobs, search, media

app = FastAPI(
    title="Prompt-Guided Lecture Video Navigation API",
    version="1.0.0",
    description="API server for prompt-guided video retrieval and slide navigation"
)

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
