import logging
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models.db_models import JobModel
from app.schemas.job import JobStatusResponse
from app.schemas.common import JobStage

logger = logging.getLogger("app.services.job_service")

class JobService:
    @staticmethod
    def get_job_status(db: Session, job_id: str) -> JobStatusResponse:
        job = db.query(JobModel).filter(JobModel.id == job_id).first()
        if not job:
            raise HTTPException(
                status_code=404,
                detail={"code": "JOB_NOT_FOUND", "message": f"Job '{job_id}' not found."},
            )

        stage = JobStage.QUEUED
        if job.status in JobStage._value2member_map_:
            stage = JobStage(job.status)

        return JobStatusResponse(
            job_id=job.id,
            video_id=job.video_id,
            status=stage,
            progress_percent=job.progress_percent,
            detail_message=job.detail_message,
            error=job.error,
            started_at=job.started_at,
            finished_at=job.finished_at,
        )
