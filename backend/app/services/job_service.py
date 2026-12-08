from datetime import datetime, timezone
import logging
from typing import Optional
from fastapi import HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from app.models.db_models import JobModel, UserModel, VideoModel, generate_id
from app.schemas.job import JobStageStatus, JobStatusResponse, ReprocessRequest, ReprocessResponse
from app.services.access_service import can_view_video, get_video_for_edit
from app.services.index_state import index_state
from app.core.hardware import parse_effort, thread_budget
from app.services.mock_pipeline import run_mock_pipeline
from app.schemas.common import JobStage, TERMINAL_JOB_STATUSES

logger = logging.getLogger("app.services.job_service")


def _stage_percent(row) -> int:
    if row.status in ("done", "failed", "skipped"):
        return 100
    if row.status != "running" or not row.total:
        return 0
    return int(max(0.0, min(100.0, 100.0 * (row.done or 0.0) / row.total)))

class JobService:
    @staticmethod
    def get_job_status(db: Session, job_id: str, user: Optional[UserModel] = None) -> JobStatusResponse:
        job = db.query(JobModel).filter(JobModel.id == job_id).first()
        if not job or job.video is None or not can_view_video(user, job.video):
            raise HTTPException(
                status_code=404,
                detail={"code": "JOB_NOT_FOUND", "message": f"Job '{job_id}' not found."},
            )

        stage = JobStage.QUEUED
        if job.status in JobStage._value2member_map_:
            stage = JobStage(job.status)

        stages = [
            JobStageStatus(
                stage=row.stage,
                status=row.status,
                done=row.done or 0.0,
                total=row.total,
                unit=row.unit,
                progress_percent=_stage_percent(row),
                message=row.message,
                error=row.error,
                started_at=row.started_at,
                finished_at=row.finished_at,
            )
            for row in job.stages
        ]
        video = job.video
        state = index_state(db, video) if video is not None else {}
        effort = thread_budget(job.effort)
        return JobStatusResponse(
            job_id=job.id,
            video_id=job.video_id,
            status=stage,
            progress_percent=job.progress_percent,
            detail_message=job.detail_message,
            error=job.error,
            started_at=job.started_at,
            finished_at=job.finished_at,
            stages=stages,
            searchable=state.get("searchable", False),
            indexed_modalities=state.get("indexed_modalities", []),
            ocr_slides_indexed=state.get("ocr_slides_indexed", 0),
            slide_count=(video.slide_count or 0) if video is not None else 0,
            effort=effort.level,
            cpu_threads=effort.as_dict(),
        )

    @staticmethod
    def reprocess_video(
        db: Session,
        video_id: str,
        req: ReprocessRequest,
        background_tasks: Optional[BackgroundTasks] = None,
        user: Optional[UserModel] = None,
    ) -> ReprocessResponse:
        if user is not None:
            video = get_video_for_edit(db, video_id, user)
        else:
            video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
            if not video:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
                )

        active = (
            db.query(JobModel)
            .filter(JobModel.video_id == video_id, JobModel.status.notin_(TERMINAL_JOB_STATUSES))
            .first()
        )
        if active is not None:
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "JOB_IN_PROGRESS",
                    "message": f"Video '{video_id}' is already being processed (job '{active.id}').",
                },
            )

        effort_level = parse_effort(req.effort)
        job = JobModel(
            id=generate_id("job"),
            video_id=video_id,
            effort=effort_level.value,
            status="queued",
            progress_percent=0,
            detail_message="Reprocessing job enqueued.",
            started_at=datetime.now(timezone.utc),
        )
        db.add(job)
        video.status = "processing"
        db.commit()
        db.refresh(job)

        if background_tasks is not None:
            background_tasks.add_task(run_mock_pipeline, video_id=video_id, job_id=job.id)

        logger.info(
            f"Video reprocessing enqueued: video_id='{video_id}', job_id='{job.id}', effort='{effort_level.value}'"
        )

        return ReprocessResponse(
            video_id=video_id,
            job_id=job.id,
            status="queued",
            message="Reprocessing job enqueued.",
            effort=effort_level,
        )
