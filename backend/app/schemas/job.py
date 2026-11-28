from pydantic import BaseModel
from typing import Dict, List, Optional
from datetime import datetime
from app.core.hardware import EffortLevel
from app.schemas.common import JobStage

class JobStageStatus(BaseModel):
    stage: str  # segmenting, visual_indexing, transcribing, ocr, finalizing
    status: str  # pending, running, done, failed, skipped
    done: float = 0.0
    total: Optional[float] = None
    unit: Optional[str] = None  # "s", "slides", "%"
    progress_percent: int = 0
    message: Optional[str] = None
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

class JobStatusResponse(BaseModel):
    job_id: str
    video_id: str
    status: JobStage
    progress_percent: int
    detail_message: Optional[str] = None
    error: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None
    # Progressive indexing: per-stage progress and what can already be searched.
    stages: List[JobStageStatus] = []
    # Hardware effort level of the job and the CPU threads it may use per engine.
    effort: Optional[EffortLevel] = None
    cpu_threads: Dict[str, int] = {}
    searchable: bool = False
    indexed_modalities: List[str] = []
    ocr_slides_indexed: int = 0
    slide_count: int = 0

class ReprocessRequest(BaseModel):
    """Re-run the full ingestion pipeline (segmenting, ASR, OCR, embeddings) on a stored video."""
    effort: Optional[EffortLevel] = None  # None: server default (HARDWARE_EFFORT)

class ReprocessResponse(BaseModel):
    video_id: str
    job_id: str
    status: str
    message: str
    effort: Optional[EffortLevel] = None
