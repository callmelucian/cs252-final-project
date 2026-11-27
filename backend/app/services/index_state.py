"""Progressive indexing state of a video, as exposed by the videos, jobs and search APIs."""
import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.db_models import JobModel, VideoModel
from app.schemas.common import TERMINAL_JOB_STATUSES

ALL_MODALITIES = ["visual", "asr", "ocr"]


def indexed_modalities(video: VideoModel) -> List[str]:
    try:
        mods = json.loads(video.indexed_modalities or "[]")
    except (TypeError, ValueError):
        mods = []
    if not mods and video.status == "ready" and not video.index_version:
        return list(ALL_MODALITIES)  # indexed before progressive indexing (or imported)
    return [m for m in ALL_MODALITIES if m in mods]


def is_searchable(video: VideoModel) -> bool:
    return video.status == "ready" or bool((video.index_version or 0) > 0 and indexed_modalities(video))


def is_partial(video: VideoModel) -> bool:
    """Searchable while still indexing: results may be incomplete."""
    return video.status == "processing" and is_searchable(video)


def active_job_id(db: Session, video_id: str) -> Optional[str]:
    job = (
        db.query(JobModel.id)
        .filter(JobModel.video_id == video_id, JobModel.status.notin_(TERMINAL_JOB_STATUSES))
        .order_by(JobModel.started_at.desc())
        .first()
    )
    return job.id if job else None


def index_state(db: Session, video: VideoModel) -> Dict[str, Any]:
    ocr_done = video.ocr_slides_indexed or 0
    if video.status == "ready" and not video.index_version:
        ocr_done = video.slide_count or 0
    return {
        "searchable": is_searchable(video),
        "indexed_modalities": indexed_modalities(video),
        "ocr_slides_indexed": ocr_done,
        "active_job_id": active_job_id(db, video.id),
    }
