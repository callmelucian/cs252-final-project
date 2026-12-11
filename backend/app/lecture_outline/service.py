import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.db_models import JobModel, SegmentModel, VideoModel

from .algorithm import MAX_MOMENTS, build_chapters, content_words
from .evidence import collect_evidence
from .models import StoredOutline
from .schemas import Chapter, OutlineEdit, OutlineState

logger = logging.getLogger(__name__)
_ALGORITHM_VERSION = 1
_workers = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lecture-outline")
_lock = Lock()
_tasks: dict[tuple[str, str], OutlineState] = {}


def _error(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


def _source_revision(db: Session, video_id: str) -> tuple[str, str]:
    latest_job = (
        select(JobModel.id).where(JobModel.video_id == VideoModel.id)
        .order_by(JobModel.started_at.desc(), JobModel.id.desc()).limit(1).scalar_subquery()
    )
    row = db.execute(select(VideoModel.status, latest_job).where(VideoModel.id == video_id)).one_or_none()
    if row is None:
        raise _error(404, "VIDEO_NOT_FOUND", "Video not found.")
    status, job_id = row
    return status, f"{_ALGORITHM_VERSION}:{job_id or 'legacy'}"


def _saved(db: Session, video_id: str, revision: str) -> OutlineState | None:
    row = db.get(StoredOutline, video_id)
    if row is None or row.source_revision != revision:
        return None
    return OutlineState.model_validate_json(row.payload)


def _state(db: Session, video_id: str, status: str, revision: str) -> OutlineState:
    if status in {"queued", "processing"}:
        return OutlineState(status="waiting", message="Waiting for video preprocessing to finish…")
    if status != "ready":
        return OutlineState(status="unavailable", message="This video has no usable processed content.")

    cached = _saved(db, video_id, revision)
    if cached is not None:
        return cached
    return _tasks.get((video_id, revision), OutlineState(status="idle", message="Ready to build an outline."))


def get_outline(db: Session, video_id: str) -> OutlineState:
    status, revision = _source_revision(db, video_id)
    with _lock:
        return _state(db, video_id, status, revision)


def start_outline(db: Session, video_id: str) -> OutlineState:
    status, revision = _source_revision(db, video_id)
    with _lock:
        state = _state(db, video_id, status, revision)
        if state.status not in {"idle", "failed"}:
            return state
        for key in [key for key in _tasks if key[0] == video_id and _tasks[key].status == "failed"]:
            del _tasks[key]
        queued = OutlineState(status="queued", message="Waiting for the outline worker…")
        _tasks[(video_id, revision)] = queued
        _workers.submit(_build_outline, video_id, revision)
        return queued


def _build_outline(video_id: str, revision: str) -> None:
    key = (video_id, revision)

    def progress(percent: int, message: str) -> None:
        with _lock:
            _tasks[key] = OutlineState(status="running", progress=percent, message=message)

    failed = False
    try:
        progress(10, "Reading saved slide text and transcript…")
        with SessionLocal() as db:
            if _source_revision(db, video_id) != ("ready", revision) or _saved(db, video_id, revision):
                return
            video = db.get(VideoModel, video_id)
            segments = db.scalars(
                select(SegmentModel).where(SegmentModel.video_id == video_id).order_by(SegmentModel.start_time)
            ).all()
            duration = max(video.duration or 0, max((segment.end_time for segment in segments), default=0))
        evidence = collect_evidence(segments)
        chapters = build_chapters(evidence, duration, progress)
        sources = sorted({item.source for item in evidence if 0 <= item.time < duration and len(set(content_words(item.text))) >= 2})
        result = OutlineState(
            status="ready" if chapters else "unavailable",
            progress=100,
            message="Lecture outline is ready." if chapters else "No usable slide text or timed transcript is available.",
            sources=sources,
            chapters=chapters,
        )
        progress(92, "Saving the outline…")
        with SessionLocal() as db:
            if _source_revision(db, video_id) != ("ready", revision) or _saved(db, video_id, revision):
                return
            previous = db.get(StoredOutline, video_id)
            # A client holding an old outline must not overwrite a regenerated one.
            result.version = previous.version + 1 if previous else 1
            db.merge(StoredOutline(
                video_id=video_id, source_revision=revision, version=result.version, payload=result.model_dump_json(),
            ))
            db.commit()
    except HTTPException as exc:
        # Deleting a lecture while its outline waits in the queue can remove its source.
        if exc.status_code != 404:
            failed = True
            logger.exception("Could not build lecture outline for %s", video_id)
    except Exception:
        failed = True
        logger.exception("Could not build lecture outline for %s", video_id)
    finally:
        with _lock:
            if failed:
                _tasks[key] = OutlineState(status="failed", message="Could not build the outline. Try again.")
            else:
                _tasks.pop(key, None)


def edit_outline(db: Session, video_id: str, edit: OutlineEdit) -> OutlineState:
    status, revision = _source_revision(db, video_id)
    saved = _saved(db, video_id, revision) if status == "ready" else None
    if saved is None or saved.status != "ready" or saved.version != edit.version:
        raise _error(409, "OUTLINE_CHANGED", "The outline changed. Reload it before editing.")

    duration = saved.chapters[-1].end
    starts = [chapter.start for chapter in edit.chapters] + [duration]
    if starts[0] != 0 or any(start >= end for start, end in zip(starts, starts[1:])):
        raise _error(422, "INVALID_CHAPTER_TIMES", "Chapter times must start at zero, increase, and stay within the video.")

    moments = [moment for chapter in saved.chapters for moment in chapter.moments]
    chapters = [
        Chapter(title=chapter.title, start=chapter.start, end=end,
                moments=[moment for moment in moments if chapter.start <= moment.time < end][:MAX_MOMENTS])
        for chapter, end in zip(edit.chapters, starts[1:])
    ]
    updated = saved.model_copy(update={"chapters": chapters, "version": saved.version + 1})
    write = db.execute(
        update(StoredOutline)
        .where(StoredOutline.video_id == video_id, StoredOutline.source_revision == revision, StoredOutline.version == edit.version)
        .values(version=updated.version, payload=updated.model_dump_json())
    )
    if write.rowcount != 1:
        raise _error(409, "OUTLINE_CHANGED", "The outline changed. Reload it before editing.")
    db.commit()
    return updated
