import asyncio
import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import HTTPException, UploadFile, BackgroundTasks
from sqlalchemy.orm import Session

from app.core.database import UPLOADS_DIR, KEYFRAMES_DIR, INDICES_DIR, METADATA_DIR
from app.core.hardware import EffortLevel, parse_effort
from app.core.paths import resolve_stored_path
from app.models.db_models import VideoModel, SegmentModel, JobModel, CorpusModel, UserModel, generate_id
from app.services.access_service import (
    can_edit_video,
    filter_viewable_videos,
    get_corpus_for_edit,
    get_video_for_edit,
    get_video_for_view,
)
from app.schemas.video import (
    VideoUploadResponse,
    VideoListResponse,
    VideoListItem,
    VideoJobSummary,
    VideoDetailResponse,
    SegmentSummary,
    ReindexResponse,
    VideoMoveRequest,
    VideoMoveResponse,
    VideoUpdateRequest,
)
from app.schemas.common import JobStage, VideoStatus
from app.services.mock_pipeline import run_mock_pipeline
from app.services.metadata_extractor import MetadataExtractor
from app.services.index_state import active_job_id, index_state

logger = logging.getLogger("app.services.video_service")

# Accepted upload containers (lower-case extensions).
ALLOWED_VIDEO_EXTENSIONS = (".mp4", ".mkv", ".mov", ".webm")
# Default upload cap: 1 GiB, matching nginx's client_max_body_size in frontend/nginx.conf.
DEFAULT_MAX_UPLOAD_BYTES = 1024 * 1024 * 1024
# Default soft app storage quota: 5 GiB across uploaded videos, keyframes, and indices.
DEFAULT_STORAGE_QUOTA_BYTES = 5 * 1024 * 1024 * 1024
UPLOAD_CHUNK_BYTES = 1024 * 1024


def _positive_int_env(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, default))
    except ValueError:
        return default
    return value if value > 0 else default


def max_upload_bytes() -> int:
    """MAX_UPLOAD_BYTES env override (bytes); invalid or non-positive values use the default."""
    return _positive_int_env("MAX_UPLOAD_BYTES", DEFAULT_MAX_UPLOAD_BYTES)


def storage_quota_bytes() -> int:
    """STORAGE_QUOTA_BYTES env override (bytes); invalid or non-positive values use the default."""
    return _positive_int_env("STORAGE_QUOTA_BYTES", DEFAULT_STORAGE_QUOTA_BYTES)


async def _save_upload(file: UploadFile, dest: Path, limit: int) -> int:
    """Stream the upload to ``dest`` in chunks; 413 (and no file left behind) past ``limit`` bytes."""
    import aiofiles

    written = 0
    try:
        async with aiofiles.open(dest, "wb") as out:
            while chunk := await file.read(UPLOAD_CHUNK_BYTES):
                written += len(chunk)
                if written > limit:
                    raise HTTPException(
                        status_code=413,
                        detail={
                            "code": "VIDEO_TOO_LARGE",
                            "message": f"Video exceeds the maximum upload size of {limit} bytes.",
                        },
                    )
                await out.write(chunk)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return written

def _needs_decodable_video() -> bool:
    """A real slide segmenter has to decode the file; the mock one accepts any bytes (demos, tests)."""
    from app.pipeline.ingestion.segmenter import DefaultVisualSegmenter
    from app.pipeline.orchestrator import default_orchestrator

    return not isinstance(default_orchestrator.segmenter, DefaultVisualSegmenter)


class VideoService:
    @staticmethod
    async def upload_video(
        db: Session,
        file: UploadFile,
        title: Optional[str] = None,
        corpus_id: Optional[str] = None,
        background_tasks: Optional[BackgroundTasks] = None,
        effort: Optional[EffortLevel] = None,
        user: Optional[UserModel] = None,
    ) -> VideoUploadResponse:
        if corpus_id:
            if user is not None:
                get_corpus_for_edit(db, corpus_id, user)
            else:
                corpus = db.query(CorpusModel).filter(CorpusModel.id == corpus_id).first()
                if not corpus:
                    raise HTTPException(
                        status_code=404,
                        detail={"code": "CORPUS_NOT_FOUND", "message": f"Corpus '{corpus_id}' not found."},
                    )

        file_ext = Path(file.filename or "").suffix.lower()
        if file_ext not in ALLOWED_VIDEO_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "VIDEO_UNSUPPORTED_FORMAT",
                    "message": (
                        f"Unsupported video format '{file_ext or file.filename}'. "
                        f"Allowed: {', '.join(ALLOWED_VIDEO_EXTENSIONS)}."
                    ),
                },
            )

        video_id = generate_id("vid")
        job_id = generate_id("job")
        saved_filename = f"{video_id}{file_ext}"
        file_path = UPLOADS_DIR / saved_filename

        # Stream the upload to disk without blocking the event loop, enforcing the size cap.
        await _save_upload(file, file_path, max_upload_bytes())

        if _needs_decodable_video() and not await asyncio.to_thread(MetadataExtractor.can_decode, file_path):
            file_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "VIDEO_UNREADABLE",
                    "message": (
                        f"'{file.filename}' could not be decoded as a video (corrupt file or unsupported codec)."
                    ),
                },
            )

        # OpenCV metadata probing is blocking: run it in a worker thread.
        meta = await asyncio.to_thread(MetadataExtractor.extract_stream_metadata, file_path)

        display_title = title if title else (file.filename or "Untitled Video")

        video = VideoModel(
            id=video_id,
            corpus_id=corpus_id,
            owner_id=user.id if user is not None else None,
            title=display_title,
            filename=saved_filename,
            file_path=saved_filename,  # relative to UPLOADS_DIR (portable across hosts)
            duration=meta.duration,
            resolution=meta.resolution,
            fps=meta.fps,
            frame_count=meta.frame_count,
            file_size_bytes=meta.file_size_bytes,
            status="processing",
            slide_count=0,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(video)

        effort_level = parse_effort(effort)
        job = JobModel(
            id=job_id,
            video_id=video_id,
            effort=effort_level.value,
            status="queued",
            progress_percent=0,
            detail_message="Video uploaded. Waiting for preprocessing pipeline.",
            started_at=datetime.now(timezone.utc),
        )
        db.add(job)
        db.commit()
        db.refresh(video)
        db.refresh(job)

        if background_tasks is not None:
            background_tasks.add_task(run_mock_pipeline, video_id=video.id, job_id=job.id)

        logger.info(
            f"Video uploaded: id='{video.id}', title='{video.title}', size={meta.file_size_bytes}B, "
            f"duration={meta.duration:.2f}s, job='{job.id}'"
        )

        return VideoUploadResponse(
            video_id=video.id,
            title=video.title,
            job_id=job.id,
            status="queued",
            message="Video uploaded successfully. Offline preprocessing initiated.",
            effort=effort_level,
        )

    @staticmethod
    def list_videos(
        db: Session,
        corpus_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
        user: Optional[UserModel] = None,
    ) -> VideoListResponse:
        query = filter_viewable_videos(db.query(VideoModel), user)
        if corpus_id:
            query = query.filter(VideoModel.corpus_id == corpus_id)
        if status:
            query = query.filter(VideoModel.status == status)

        total = query.count()
        videos = query.order_by(VideoModel.created_at.desc()).offset(offset).limit(limit).all()

        # Latest job per listed video (one query), so clients can resume polling.
        latest_jobs = {}
        if videos:
            jobs = (
                db.query(JobModel)
                .filter(JobModel.video_id.in_([v.id for v in videos]))
                .order_by(JobModel.started_at.asc())
                .all()
            )
            for j in jobs:
                latest_jobs[j.video_id] = j  # ascending order: the last one wins

        items = [VideoService._list_item(db, v, latest_jobs.get(v.id), user=user) for v in videos]
        return VideoListResponse(total=total, items=items)

    @staticmethod
    def _list_item(
        db: Session,
        v: VideoModel,
        latest_job: Optional[JobModel],
        user: Optional[UserModel] = None,
    ) -> VideoListItem:
        st = VideoStatus.READY
        if v.status == "processing":
            st = VideoStatus.PROCESSING
        elif v.status == "failed":
            st = VideoStatus.FAILED
        return VideoListItem(
            video_id=v.id,
            title=v.title,
            duration=v.duration or 0.0,
            status=st,
            slide_count=v.slide_count or 0,
            corpus_id=v.corpus_id,
            owner_id=v.owner_id,
            can_edit=can_edit_video(user, v),
            created_at=v.created_at,
            updated_at=v.updated_at,
            latest_job=VideoService._job_summary(latest_job),
            **index_state(db, v),
        )

    @staticmethod
    def _require_corpus(db: Session, corpus_id: Optional[str], user: Optional[UserModel] = None) -> None:
        if not corpus_id:
            return
        if user is not None:
            get_corpus_for_edit(db, corpus_id, user)
            return
        if not db.query(CorpusModel.id).filter(CorpusModel.id == corpus_id).first():
            raise HTTPException(
                status_code=404,
                detail={"code": "CORPUS_NOT_FOUND", "message": f"Corpus '{corpus_id}' not found."},
            )

    @staticmethod
    def update_video(
        db: Session,
        video_id: str,
        req: VideoUpdateRequest,
        user: Optional[UserModel] = None,
    ) -> VideoListItem:
        """Rename a video and/or move it to another corpus (corpus_id null = uncategorized)."""
        if user is not None:
            video = get_video_for_edit(db, video_id, user)
        else:
            video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
            if not video:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
                )
        if req.title is not None:
            video.title = req.title
        if "corpus_id" in req.model_fields_set:
            VideoService._require_corpus(db, req.corpus_id, user=user)
            video.corpus_id = req.corpus_id
        video.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(video)
        latest = (
            db.query(JobModel).filter(JobModel.video_id == video.id).order_by(JobModel.started_at.desc()).first()
        )
        return VideoService._list_item(db, video, latest, user=user)

    @staticmethod
    def move_videos(
        db: Session,
        req: VideoMoveRequest,
        user: Optional[UserModel] = None,
    ) -> VideoMoveResponse:
        """Move several videos to one corpus (or uncategorized). Unknown video ids are reported, not moved."""
        VideoService._require_corpus(db, req.corpus_id, user=user)
        wanted = list(dict.fromkeys(req.video_ids))
        if user is not None:
            visible = filter_viewable_videos(db.query(VideoModel), user).filter(VideoModel.id.in_(wanted)).all()
            if any(not can_edit_video(user, v) for v in visible):
                raise HTTPException(
                    status_code=403,
                    detail={
                        "code": "FORBIDDEN",
                        "message": "You do not have permission to move one or more selected lectures.",
                    },
                )
            found = {v.id for v in visible}
        else:
            found = {row.id for row in db.query(VideoModel.id).filter(VideoModel.id.in_(wanted)).all()}
        if found:
            db.query(VideoModel).filter(VideoModel.id.in_(found)).update(
                {VideoModel.corpus_id: req.corpus_id, VideoModel.updated_at: datetime.now(timezone.utc)},
                synchronize_session=False,
            )
            db.commit()
        return VideoMoveResponse(
            corpus_id=req.corpus_id,
            moved=len(found),
            not_found=[v for v in wanted if v not in found],
        )

    @staticmethod
    def _job_summary(job: Optional[JobModel]) -> Optional[VideoJobSummary]:
        if job is None:
            return None
        stage = JobStage(job.status) if job.status in JobStage._value2member_map_ else JobStage.QUEUED
        return VideoJobSummary(
            job_id=job.id,
            status=stage,
            progress_percent=job.progress_percent or 0,
            detail_message=job.detail_message,
            error=job.error,
        )

    @staticmethod
    def get_video(db: Session, video_id: str, user: Optional[UserModel] = None) -> VideoDetailResponse:
        video = get_video_for_view(db, video_id, user)

        segments = [
            SegmentSummary(
                segment_id=seg.id,
                start_time=seg.start_time,
                end_time=seg.end_time,
                keyframe_thumbnail_url=f"/api/v1/media/keyframes/{video.id}/{seg.id}.jpg",
                ocr_text_preview=seg.ocr_text[:80] + "..." if len(seg.ocr_text) > 80 else seg.ocr_text,
                has_figures=seg.has_figures,
            )
            for seg in video.segments
        ]

        st = VideoStatus.READY
        if video.status == "processing":
            st = VideoStatus.PROCESSING
        elif video.status == "failed":
            st = VideoStatus.FAILED

        return VideoDetailResponse(
            video_id=video.id,
            title=video.title,
            duration=video.duration or 0.0,
            status=st,
            resolution=video.resolution or "1920x1080",
            fps=video.fps or 30.0,
            corpus_id=video.corpus_id,
            slide_count=video.slide_count or len(segments),
            segments=segments,
            owner_id=video.owner_id,
            can_edit=can_edit_video(user, video),
            created_at=video.created_at,
            **index_state(db, video),
        )

    @staticmethod
    def delete_video(db: Session, video_id: str, user: Optional[UserModel] = None) -> None:
        if user is not None:
            video = get_video_for_edit(db, video_id, user)
        else:
            video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
            if not video:
                raise HTTPException(
                    status_code=404,
                    detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
                )

        source = resolve_stored_path(video.file_path, UPLOADS_DIR)
        if source is not None and source.is_file():
            try:
                os.remove(source)
            except OSError:
                pass

        keyframe_dir = KEYFRAMES_DIR / video_id
        if keyframe_dir.exists():
            shutil.rmtree(keyframe_dir, ignore_errors=True)

        index_dir = INDICES_DIR / video_id
        if index_dir.exists():
            shutil.rmtree(index_dir, ignore_errors=True)

        meta_file = METADATA_DIR / f"{video_id}.json"
        if meta_file.exists():
            try:
                os.remove(meta_file)
            except OSError:
                pass

        db.delete(video)
        db.commit()
        logger.info(f"Video deleted: id='{video_id}', title='{video.title}'")
        return None

    @staticmethod
    def reindex_video(db: Session, video_id: str, user: Optional[UserModel] = None) -> ReindexResponse:
        """Re-embed a video's stored segments and rebuild its FAISS/BM25 indices (no re-ingestion).

        Synchronous on purpose: the router runs it in a worker thread, so embedding every
        slide (a SigLIP2 forward pass each) does not block the server's event loop.
        """
        from app.pipeline.orchestrator import ReindexInProgress, default_orchestrator

        if user is not None:
            get_video_for_edit(db, video_id, user)
        elif not db.query(VideoModel.id).filter(VideoModel.id == video_id).first():
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )
        job_id = active_job_id(db, video_id)
        if job_id:
            # The running job publishes this video's index itself; a reindex now would race it.
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "JOB_IN_PROGRESS",
                    "message": f"Video '{video_id}' is being processed (job '{job_id}'); reindex it when the job ends.",
                },
            )
        try:
            result = asyncio.run(default_orchestrator.reindex_video(db=db, video_id=video_id))
        except LookupError:
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )
        except ReindexInProgress:
            raise HTTPException(
                status_code=409,
                detail={"code": "REINDEX_IN_PROGRESS", "message": f"Video '{video_id}' is already being reindexed."},
            )
        return ReindexResponse(**result)
