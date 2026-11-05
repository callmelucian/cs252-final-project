from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from app.schemas.common import JobStage, PreprocessingMode

class JobStatusResponse(BaseModel):
    job_id: str
    video_id: str
    status: JobStage
    progress_percent: int
    detail_message: Optional[str] = None
    error: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None

class ReprocessRequest(BaseModel):
    mode: PreprocessingMode = PreprocessingMode.DEEP

class ReprocessResponse(BaseModel):
    video_id: str
    job_id: str
    status: str
    message: str
