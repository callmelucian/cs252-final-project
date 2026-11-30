import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Union, List
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.database import METADATA_DIR, KEYFRAMES_DIR
from app.core.paths import resolve_stored_path, to_stored_path
from app.models.db_models import VideoModel, SegmentModel, generate_id
from app.services.index_state import active_job_id
from app.schemas.common import VideoStatus, FigureType
from app.schemas.metadata import (
    VideoStreamMetadata,
    VideoMetadataDetail,
    SegmentMetadataDetail,
    OCRBlockDetail,
    FigureDetail,
    TimedWordDetail,
    CanonicalVideoMetadata,
    CanonicalSegmentSchema,
    ModelsUsedSchema,
    MetadataImportResponse,
)

logger = logging.getLogger(__name__)

class MetadataService:
    @staticmethod
    def get_video_metadata(db: Session, video_id: str) -> VideoMetadataDetail:
        video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
        if not video:
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )

        segment_details: List[SegmentMetadataDetail] = []
        for seg in video.segments:
            # Parse OCR blocks
            ocr_blocks = []
            try:
                raw_ocr = json.loads(seg.ocr_json or "[]")
                for b in raw_ocr:
                    ocr_blocks.append(OCRBlockDetail(**b))
            except Exception:
                pass

            # Parse figures
            figures = []
            try:
                raw_fig = json.loads(seg.figures_json or "[]")
                for f in raw_fig:
                    f_type = FigureType(f.get("type", "diagram")) if f.get("type") in FigureType._value2member_map_ else FigureType.DIAGRAM
                    figures.append(
                        FigureDetail(
                            type=f_type,
                            bbox=f.get("bbox", [0.0, 0.0, 1.0, 1.0]),
                            dominant_colors=f.get("dominant_colors", []),
                            confidence=f.get("confidence", 1.0),
                        )
                    )
            except Exception:
                pass

            # Parse ASR words
            asr_words = []
            try:
                raw_words = json.loads(seg.asr_words_json or "[]")
                for w in raw_words:
                    asr_words.append(TimedWordDetail(**w))
            except Exception:
                pass

            segment_details.append(
                SegmentMetadataDetail(
                    segment_id=seg.id,
                    index=seg.segment_index,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    keyframe_thumbnail_url=f"/api/v1/media/keyframes/{video.id}/{seg.id}.jpg",
                    keyframe_hash=seg.keyframe_hash,
                    ocr_text=seg.ocr_text or "",
                    ocr_blocks=ocr_blocks,
                    figures=figures,
                    asr_transcript=seg.asr_transcript or "",
                    asr_words=asr_words,
                    has_figures=seg.has_figures,
                )
            )

        st = VideoStatus.READY
        if video.status == "processing":
            st = VideoStatus.PROCESSING
        elif video.status == "failed":
            st = VideoStatus.FAILED

        return VideoMetadataDetail(
            video_id=video.id,
            title=video.title,
            duration=video.duration or 0.0,
            fps=video.fps or 30.0,
            resolution=video.resolution or "1920x1080",
            frame_count=video.frame_count or 0,
            file_size_bytes=video.file_size_bytes or 0,
            status=st,
            corpus_id=video.corpus_id,
            slide_count=video.slide_count or len(segment_details),
            created_at=video.created_at,
            updated_at=video.updated_at,
            segments=segment_details,
        )

    @staticmethod
    def save_stream_metadata(db: Session, video_id: str, meta: VideoStreamMetadata) -> VideoModel:
        video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
        if not video:
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )

        video.duration = meta.duration
        video.resolution = meta.resolution
        video.fps = meta.fps
        video.frame_count = meta.frame_count
        video.file_size_bytes = meta.file_size_bytes
        video.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(video)
        return video

    @staticmethod
    def export_canonical_metadata(
        db: Session,
        video_id: str,
        output_path: Optional[Path] = None,
    ) -> CanonicalVideoMetadata:
        video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
        if not video:
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )

        # Parse resolution width/height
        res_dict = None
        if video.resolution and "x" in video.resolution:
            try:
                parts = video.resolution.split("x")
                res_dict = {"width": int(parts[0]), "height": int(parts[1])}
            except Exception:
                res_dict = {"width": 1920, "height": 1080}

        segments_export: List[CanonicalSegmentSchema] = []
        for seg in video.segments:
            ocr_blocks = []
            try:
                raw_ocr = json.loads(seg.ocr_json or "[]")
                ocr_blocks = [OCRBlockDetail(**b) for b in raw_ocr]
            except Exception:
                pass

            figures = []
            try:
                raw_fig = json.loads(seg.figures_json or "[]")
                for f in raw_fig:
                    f_type = FigureType(f.get("type", "diagram")) if f.get("type") in FigureType._value2member_map_ else FigureType.DIAGRAM
                    figures.append(FigureDetail(
                        type=f_type,
                        bbox=f.get("bbox", [0.0, 0.0, 1.0, 1.0]),
                        dominant_colors=f.get("dominant_colors", []),
                        confidence=f.get("confidence", 1.0),
                    ))
            except Exception:
                pass

            asr_words = []
            try:
                raw_words = json.loads(seg.asr_words_json or "[]")
                asr_words = [TimedWordDetail(**w) for w in raw_words]
            except Exception:
                pass

            segments_export.append(
                CanonicalSegmentSchema(
                    segment_id=seg.id,
                    index=seg.segment_index,
                    start=seg.start_time,
                    end=seg.end_time,
                    keyframe=seg.keyframe_path or f"{seg.id}.jpg",
                    keyframe_hash=seg.keyframe_hash or "",
                    ocr_text=seg.ocr_text or "",
                    ocr=ocr_blocks,
                    figures=figures,
                    asr_transcript=seg.asr_transcript or "",
                    asr_words=asr_words,
                )
            )

        canonical = CanonicalVideoMetadata(
            schema_version="1.0.0",
            video_id=video.id,
            title=video.title,
            duration=video.duration or 0.0,
            video_path=video.filename or f"{video.id}.mp4",
            fps=video.fps or 30.0,
            resolution=res_dict,
            created_at=video.created_at.isoformat() if video.created_at else datetime.now(timezone.utc).isoformat(),
            models_used=ModelsUsedSchema(
                segmenter="dual_trigger_phash",
                ocr="ppstructurev3",
                asr="faster-whisper-small",
            ),
            segments=segments_export,
        )

        # Write to disk
        target_path = output_path or (METADATA_DIR / f"{video.id}.json")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(canonical.model_dump_json(indent=2), encoding="utf-8")
        logger.info(f"Canonical metadata exported for video '{video.id}' -> {target_path}")

        return canonical

    @staticmethod
    def _importable_segment_id(db: Session, video_id: str, wanted: Optional[str], used: set) -> str:
        """
        Keep the exported segment id when it is free; segment ids are global primary keys,
        so an id owned by another video (or repeated in the payload) gets a fresh one.
        """
        if wanted and wanted not in used:
            owner = db.query(SegmentModel.video_id).filter(SegmentModel.id == wanted).first()
            if owner is None or owner.video_id == video_id:
                return wanted
        return generate_id("seg")

    @staticmethod
    def _rebuild_search_index(db: Session, video_id: str) -> None:
        """Run the orchestrator's async reindex from this synchronous service."""
        import asyncio
        import concurrent.futures
        from app.pipeline.orchestrator import default_orchestrator  # lazy: orchestrator imports this module

        def run():
            return asyncio.run(default_orchestrator.reindex_video(db=db, video_id=video_id))

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            run()
            return
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(run).result()

    @staticmethod
    def import_canonical_metadata(
        db: Session,
        video_id: str,
        data: Union[dict, CanonicalVideoMetadata],
    ) -> MetadataImportResponse:
        logger.warning(
            f"Importing metadata for video '{video_id}'. "
            "WARNING: Importing metadata bypasses the normal ingestion pipeline and should not be used in normal circumstances."
        )

        canonical = data if isinstance(data, CanonicalVideoMetadata) else CanonicalVideoMetadata.model_validate(data)

        video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
        if not video:
            raise HTTPException(
                status_code=404,
                detail={"code": "VIDEO_NOT_FOUND", "message": f"Video '{video_id}' not found."},
            )
        job_id = active_job_id(db, video_id)
        if job_id:
            # The running job replaces the segments and the index itself; importing now would race it.
            raise HTTPException(
                status_code=409,
                detail={"code": "JOB_IN_PROGRESS", "message": f"Video '{video_id}' is being processed (job '{job_id}')."},
            )

        # Update video stream & general attributes
        if canonical.title:
            video.title = canonical.title
        video.duration = canonical.duration
        video.fps = canonical.fps
        if canonical.resolution:
            video.resolution = f"{canonical.resolution.get('width', 1920)}x{canonical.resolution.get('height', 1080)}"
        video.slide_count = len(canonical.segments)
        video.status = "ready"
        video.updated_at = datetime.now(timezone.utc)

        # Remove previous segments and replace with imported ones
        db.query(SegmentModel).filter(SegmentModel.video_id == video_id).delete()

        db.flush()

        created_segments: List[SegmentModel] = []
        used_ids: set = set()

        keyframe_dir = KEYFRAMES_DIR / video_id
        keyframe_dir.mkdir(parents=True, exist_ok=True)

        for seg_data in canonical.segments:
            seg_id = MetadataService._importable_segment_id(db, video_id, seg_data.segment_id, used_ids)
            used_ids.add(seg_id)
            if seg_data.ocr_text is not None:
                ocr_text = seg_data.ocr_text
            else:  # older export: the slide text is the non-formula OCR blocks
                ocr_text = " ".join(b.text for b in seg_data.ocr if not b.is_formula)
            ocr_json = json.dumps([b.model_dump() for b in seg_data.ocr])
            figures_json = json.dumps([f.model_dump() for f in seg_data.figures])
            asr_words_json = json.dumps([w.model_dump() for w in seg_data.asr_words])
            has_figures = len(seg_data.figures) > 0

            # Keyframe paths are stored relative to KEYFRAMES_DIR ("<video_id>/<file>.jpg").
            if seg_data.keyframe:
                raw_kf = seg_data.keyframe.replace("\\", "/")
                if "/" not in raw_kf:  # bare file name: it lives in this video's folder
                    raw_kf = f"{video_id}/{raw_kf}"
                resolved_kf = resolve_stored_path(raw_kf, KEYFRAMES_DIR)
                kf_path = to_stored_path(resolved_kf, KEYFRAMES_DIR) if resolved_kf else raw_kf
            else:
                kf_path = to_stored_path(keyframe_dir / f"{seg_id}.jpg", KEYFRAMES_DIR)

            seg = SegmentModel(
                id=seg_id,
                video_id=video_id,
                segment_index=seg_data.index,
                start_time=seg_data.start,
                end_time=seg_data.end,
                keyframe_hash=seg_data.keyframe_hash,
                keyframe_path=kf_path,
                ocr_text=ocr_text,
                ocr_json=ocr_json,
                asr_transcript=seg_data.asr_transcript or "",
                asr_words_json=asr_words_json,
                has_figures=has_figures,
                figures_json=figures_json,
            )
            db.add(seg)
            created_segments.append(seg)

        db.commit()

        # Rebuild FAISS + BM25 from the imported segments exactly as /reindex does
        # (current embedder, same index text as ingestion, old vectors dropped).
        index_note = "synced search indices"
        try:
            MetadataService._rebuild_search_index(db, video_id)
        except Exception as e:
            logger.error(f"Error rebuilding search index for video '{video_id}': {e}", exc_info=True)
            index_note = f"but the search index rebuild failed ({type(e).__name__}); run POST /videos/{video_id}/reindex"

        # Save metadata.json to disk
        try:
            meta_path = METADATA_DIR / f"{video_id}.json"
            meta_path.write_text(canonical.model_dump_json(indent=2), encoding="utf-8")
        except Exception as e:
            logger.error(f"Error saving canonical metadata to disk for '{video_id}': {e}")

        return MetadataImportResponse(
            status="success",
            video_id=video_id,
            slide_count=len(created_segments),
            duration=video.duration,
            warning="Importing metadata bypasses normal ingestion pipeline and should not be used in normal circumstances.",
            message=f"Successfully imported {len(created_segments)} segments and {index_note}.",
        )
