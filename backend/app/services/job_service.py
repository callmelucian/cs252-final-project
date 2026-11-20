from datetime import datetime, timezone
import logging
from typing import Optional
from fastapi import HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from app.models.db_models import JobModel, VideoModel, generate_id
from app.schemas.job import JobStatusResponse, ReprocessRequest, ReprocessResponse
from app.schemas.common import JobStage
from app.services.mock_pipeline import run_mock_pipeline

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

    @staticmethod
    def reprocess_video(
        db: Session,
        video_id: str,
        req: ReprocessRequest,
        background_tasks: Optional[BackgroundTasks] = None,
    ) -> ReprocessResponse:
        video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
        if not video:
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )

        job_id = generate_id("job")
        mode_str = req.mode.value if hasattr(req.mode, "value") else str(req.mode)
        job = JobModel(
            id=job_id,
            video_id=video_id,
            mode=mode_str,
            status="queued",
            progress_percent=0,
            detail_message=f"{mode_str.capitalize()} reprocessing job enqueued.",
            started_at=datetime.now(timezone.utc),
        )
        db.add(job)
        video.status = "processing"
        db.commit()
        db.refresh(job)

        if background_tasks is not None:
            background_tasks.add_task(run_mock_pipeline, video_id=video_id, job_id=job.id, mode=mode_str)

        logger.info(f"Video reprocessing enqueued: video_id='{video_id}', job_id='{job.id}', mode='{mode_str}'")

        return ReprocessResponse(
            video_id=video_id,
            job_id=job.id,
            status="queued",
            message=f"{mode_str.capitalize()} reprocessing job enqueued.",
        )
