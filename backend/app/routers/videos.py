from typing import Optional
from fastapi import APIRouter, UploadFile, File, Form, Query, status
from app.schemas.video import (
    VideoUploadResponse,
    VideoListResponse,
    VideoDetailResponse,
)
from app.schemas.job import ReprocessRequest, ReprocessResponse
from app.schemas.common import PreprocessingMode
from app.services.video_service import VideoService
from app.services.job_service import JobService

router = APIRouter(prefix="/videos", tags=["Videos"])

@router.post(
    "/upload",
    response_model=VideoUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload Video",
    description="Upload an individual lecture video file to trigger background indexing.",
)
async def upload_video(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    mode: PreprocessingMode = Form(PreprocessingMode.BASIC),
    corpus_id: Optional[str] = Form(None),
):
    return VideoService.upload_video(
        filename=file.filename or "uploaded_video.mp4",
        title=title,
        mode=mode,
        corpus_id=corpus_id,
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
):
    return VideoService.list_videos(
        corpus_id=corpus_id,
        status=status,
        limit=limit,
        offset=offset,
    )

@router.get(
    "/{video_id}",
    response_model=VideoDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Video Details",
    description="Fetch comprehensive metadata and segment breakdown for a single video.",
)
def get_video_details(video_id: str):
    return VideoService.get_video(video_id=video_id)

@router.delete(
    "/{video_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Video",
    description="Deletes a video, its indexes, extracted thumbnails, and associated assets.",
)
def delete_video(video_id: str):
    VideoService.delete_video(video_id=video_id)
    return None

@router.post(
    "/{video_id}/reprocess",
    response_model=ReprocessResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Reprocess Video",
    description="Trigger deep multimodal processing on a video originally indexed under basic mode.",
)
def reprocess_video(video_id: str, req: ReprocessRequest):
    return JobService.reprocess_video(video_id=video_id, req=req)
