from datetime import datetime, timezone
from fastapi import HTTPException
from app.schemas.job import JobStatusResponse, ReprocessRequest, ReprocessResponse
from app.schemas.common import JobStage, PreprocessingMode

class JobService:
    @staticmethod
    def get_job_status(job_id: str) -> JobStatusResponse:
        if job_id != "job_e7d23a10":
            raise HTTPException(
                status_code=404,
                detail={"code": "JOB_NOT_FOUND", "message": f"Job '{job_id}' not found."},
            )
        return JobStatusResponse(
            job_id="job_e7d23a10",
            video_id="vid_9f8a2c1b",
            status=JobStage.TRANSCRIBING,
            progress_percent=45,
            detail_message="Running speech-to-text alignment (Segment 23/52)...",
            error=None,
            started_at=datetime(2026, 10, 31, 14, 0, 5, tzinfo=timezone.utc),
            finished_at=None,
        )

    @staticmethod
    def reprocess_video(video_id: str, req: ReprocessRequest) -> ReprocessResponse:
        if video_id != "vid_9f8a2c1b":
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )
        return ReprocessResponse(
            video_id=video_id,
            job_id="job_b4c911a2",
            status="queued",
            message=f"{req.mode.capitalize()} reprocessing job enqueued.",
        )
