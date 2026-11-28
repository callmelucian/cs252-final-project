from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime
from app.core.hardware import EffortLevel
from app.schemas.common import JobStage, VideoStatus

class VideoUploadResponse(BaseModel):
    video_id: str
    title: str
    job_id: str
    status: str
    message: str
    effort: Optional[EffortLevel] = None

class VideoJobSummary(BaseModel):
    """The video's most recent ingestion job (lets clients resume progress polling)."""
    job_id: str
    status: JobStage
    progress_percent: int
    detail_message: Optional[str] = None
    error: Optional[str] = None

class IndexStateFields(BaseModel):
    """Progressive indexing state: a processing video can already be searchable."""
    searchable: bool = False
    indexed_modalities: List[str] = []  # "visual" | "asr" | "ocr"
    ocr_slides_indexed: int = 0
    active_job_id: Optional[str] = None

class VideoListItem(IndexStateFields):
    video_id: str
    title: str
    duration: float
    status: VideoStatus
    slide_count: int
    corpus_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    latest_job: Optional[VideoJobSummary] = None

class VideoListResponse(BaseModel):
    total: int
    items: List[VideoListItem]

class SegmentSummary(BaseModel):
    segment_id: str
    start_time: float
    end_time: float
    keyframe_thumbnail_url: str
    ocr_text_preview: str
    has_figures: bool

class VideoDetailResponse(IndexStateFields):
    video_id: str
    title: str
    duration: float
    status: VideoStatus
    resolution: str
    fps: float
    corpus_id: Optional[str] = None
    slide_count: int
    segments: List[SegmentSummary]
    created_at: datetime

class ReindexResponse(BaseModel):
    video_id: str
    segments_indexed: int
    previous_embedding_dim: Optional[int] = None
    embedding_dim: int
