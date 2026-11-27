"""Progressive indexing state of a video, as exposed by the videos, jobs and search APIs."""
import json
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.db_models import JobModel, VideoModel
from app.schemas.common import TERMINAL_JOB_STATUSES

ALL_MODALITIES = ["visual", "asr", "ocr"]


def _int(value: Any) -> int:
    return value if isinstance(value, int) else 0


def indexed_modalities(video: VideoModel) -> List[str]:
    try:
        mods = json.loads(video.indexed_modalities or "[]")
    except (TypeError, ValueError):
        mods = []
    if not isinstance(mods, list):
        mods = []
    if not mods and video.status != "processing" and not _int(video.index_version):
        return list(ALL_MODALITIES)  # indexed before progressive indexing (or imported)
    return [m for m in ALL_MODALITIES if m in mods]


def is_searchable(video: VideoModel) -> bool:
    """Anything not being processed is searched as before; a processing video once its index has content."""
    if video.status != "processing":
        return True
    return _int(video.index_version) > 0 and bool(indexed_modalities(video))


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
    ocr_done = _int(video.ocr_slides_indexed)
    if video.status == "ready" and not _int(video.index_version):
        ocr_done = video.slide_count or 0
    return {
        "searchable": is_searchable(video),
        "indexed_modalities": indexed_modalities(video),
        "ocr_slides_indexed": ocr_done,
        "active_job_id": active_job_id(db, video.id),
    }


_MODALITY_NAMES = {"visual": "slide images", "asr": "speech", "ocr": "slide text"}


def search_warnings(videos: List[VideoModel]) -> List[str]:
    """Warnings for search results drawn from incomplete indices."""
    out: List[str] = []
    for v in videos:
        mods = indexed_modalities(v)
        names = ", ".join(_MODALITY_NAMES[m] for m in mods)
        if v.status == "processing":
            if not is_searchable(v):
                out.append(f"'{v.title}' is still being indexed and cannot be searched yet.")
                continue
            ocr = ""
            if "ocr" in mods and _int(v.ocr_slides_indexed) < _int(v.slide_count):
                ocr = f"; slide text for {v.ocr_slides_indexed}/{v.slide_count} slides"
            out.append(
                f"'{v.title}' is still being indexed (searchable so far: {names}{ocr}); results may be incomplete."
            )
        elif v.status == "ready" and len(mods) < len(ALL_MODALITIES):
            missing = ", ".join(_MODALITY_NAMES[m] for m in ALL_MODALITIES if m not in mods)
            out.append(f"'{v.title}' was indexed without {missing} (a processing stage failed); results may be incomplete.")
    return out
