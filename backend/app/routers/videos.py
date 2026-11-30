from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form, Query, Depends, BackgroundTasks, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.hardware import EffortLevel
from app.schemas.video import (
    VideoUploadResponse,
    VideoListResponse,
    VideoDetailResponse,
    ReindexResponse,
    VideoListItem,
    VideoMoveRequest,
    VideoMoveResponse,
    VideoUpdateRequest,
)
from app.schemas.job import ReprocessRequest, ReprocessResponse
from app.services.job_service import JobService
from app.services.video_service import VideoService

router = APIRouter(prefix="/videos", tags=["Videos"])

@router.post(
    "/upload",
    response_model=VideoUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload Video",
    description="Upload an individual lecture video file to trigger background indexing.",
)
async def upload_video(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    corpus_id: Optional[str] = Form(None),
    effort: Optional[EffortLevel] = Form(None, description="Hardware effort level; default HARDWARE_EFFORT"),
    db: Session = Depends(get_db),
):
    return await VideoService.upload_video(
        db=db,
        file=file,
        title=title,
        corpus_id=corpus_id,
        background_tasks=background_tasks,
        effort=effort,
    )

@router.get(
    "",
    response_model=VideoListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Videos",
    description="Retrieve a paginated list of uploaded videos.",
)
def list_videos(
    corpus_id: Optional[str] = Query(None, description="Filter by collection"),
    status: Optional[str] = Query(None, description="Filter by status (ready, processing, failed)"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return VideoService.list_videos(
        db=db,
        corpus_id=corpus_id,
        status=status,
        limit=limit,
        offset=offset,
    )

@router.post(
    "/move",
    response_model=VideoMoveResponse,
    status_code=status.HTTP_200_OK,
    summary="Move Videos",
    description="Move several videos to one corpus (`corpus_id: null` = uncategorized). Unknown ids are listed in `not_found`.",
)
def move_videos(req: VideoMoveRequest, db: Session = Depends(get_db)):
    return VideoService.move_videos(db=db, req=req)

@router.get(
    "/{video_id}",
    response_model=VideoDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Video Details",
    description="Fetch comprehensive metadata and segment breakdown for a single video.",
)
def get_video_details(video_id: str, db: Session = Depends(get_db)):
    return VideoService.get_video(db=db, video_id=video_id)

@router.patch(
    "/{video_id}",
    response_model=VideoListItem,
    status_code=status.HTTP_200_OK,
    summary="Update Video",
    description="Rename a video and/or move it to another corpus (`corpus_id: null` = uncategorized).",
)
def update_video(video_id: str, req: VideoUpdateRequest, db: Session = Depends(get_db)):
    return VideoService.update_video(db=db, video_id=video_id, req=req)

@router.delete(
    "/{video_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Video",
    description="Deletes a video, its indexes, extracted thumbnails, and associated assets.",
)
def delete_video(video_id: str, db: Session = Depends(get_db)):
    VideoService.delete_video(db=db, video_id=video_id)
    return None

@router.post(
    "/{video_id}/reprocess",
    response_model=ReprocessResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Reprocess Video",
    description=(
        "Re-run the full ingestion pipeline (segmentation, ASR, OCR, figures, embeddings) on the "
        "stored video file, optionally at a different hardware effort level. Returns a job to poll "
        "or stream. Use /reindex instead to only re-embed existing segments."
    ),
)
def reprocess_video(
    video_id: str,
    req: ReprocessRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    return JobService.reprocess_video(db=db, video_id=video_id, req=req, background_tasks=background_tasks)

@router.post(
    "/{video_id}/reindex",
    response_model=ReindexResponse,
    status_code=status.HTTP_200_OK,
    summary="Reindex Video",
    description=(
        "Re-embed a video's stored segment text with the current embedder and rebuild its FAISS "
        "and BM25 indices, without re-running segmentation/ASR/OCR (e.g. migrate 384-d indices to 768-d). "
        "Use /reprocess to re-run the whole pipeline instead."
    ),
)
def reindex_video(video_id: str, db: Session = Depends(get_db)):
    # Plain def: FastAPI runs it in a worker thread, so re-embedding does not block the event loop.
    return VideoService.reindex_video(db=db, video_id=video_id)
