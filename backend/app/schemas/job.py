from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from app.schemas.common import JobStage

class JobStatusResponse(BaseModel):
    job_id: str
    video_id: str
    status: JobStage
    progress_percent: int
    detail_message: Optional[str] = None
    error: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None
