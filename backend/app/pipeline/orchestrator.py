"""
Pipeline Orchestrator for the CS252 Lecture Navigation System.
Coordinates the offline ingestion pipeline and the online retrieval pipeline.
Conforms to ADR: pipeline-model-io-specification.md.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import shutil
import time
from typing import List, Optional, Callable, Dict, Any
import numpy as np
from sqlalchemy.orm import Session

logger = logging.getLogger("app.pipeline.orchestrator")

from app.core.database import SessionLocal, KEYFRAMES_DIR, INDICES_DIR, UPLOADS_DIR
from app.core.paths import resolve_stored_path, to_stored_path
from app.core.search_index import SearchIndexManager
from app.models.db_models import VideoModel, SegmentModel, JobModel, CorpusModel, generate_id
from app.schemas.search import (
    SearchRequest,
    SearchResponse,
    SearchHit,
    SearchModality,
)
from app.services.metadata_service import MetadataService

# Ingestion stages
from app.pipeline.ingestion.segmenter import BaseVisualSegmenter, DefaultVisualSegmenter, _hamming
from app.pipeline.ingestion.asr import BaseASREngine, DefaultASREngine
from app.pipeline.ingestion.ocr import BaseOCREngine, DefaultOCREngine, formula_search_text
from app.pipeline.ingestion.figures import BaseFigureDetector, DefaultFigureDetector
from app.pipeline.ingestion.embedder import BaseDenseEmbedder, DefaultDenseEmbedder

# Retrieval stages
from app.pipeline.retrieval.intent_parser import BaseIntentParser, DefaultIntentParser
from app.pipeline.retrieval.retrievers import LexicalSearchEngine, DenseVectorSearchEngine
from app.pipeline.retrieval.ranker import BaseScoreFusionRanker, ReciprocalRankFusionRanker
from app.pipeline.retrieval.verifier import BaseVLMVerifier, DefaultVLMVerifier, VerificationItem
from app.schemas.pipeline import VLMVerificationRecord


def get_default_segmenter_stage() -> BaseVisualSegmenter:
    """Instantiate Segmenter based on USE_REAL_SEGMENTER env flag."""
    if os.getenv("USE_REAL_SEGMENTER", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.segmenter import PySceneDetectVisualSegmenter
        return PySceneDetectVisualSegmenter()
    return DefaultVisualSegmenter()


def get_default_asr_stage() -> BaseASREngine:
    """Instantiate ASR stage based on USE_REAL_ASR env flag."""
    if os.getenv("USE_REAL_ASR", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.asr import FasterWhisperASREngine
        return FasterWhisperASREngine()
    return DefaultASREngine()


def get_default_ocr_stage() -> BaseOCREngine:
    """Instantiate OCR stage based on USE_REAL_OCR env flag."""
    if os.getenv("USE_REAL_OCR", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.ocr import PPStructureV3OCREngine
        return PPStructureV3OCREngine()
    return DefaultOCREngine()


def get_default_figures_stage() -> BaseFigureDetector:
    """Instantiate Figure detector stage based on USE_REAL_OCR env flag."""
    if os.getenv("USE_REAL_OCR", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.figures import PPStructureV3FigureDetector
        return PPStructureV3FigureDetector()
    return DefaultFigureDetector()


def get_default_embedder_stage() -> BaseDenseEmbedder:
    """Instantiate Dense Embedder stage based on USE_REAL_EMBEDDER env flag."""
    if os.getenv("USE_REAL_EMBEDDER", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.embedder import SigLIP2DenseEmbedder
        model_name = os.getenv("EMBEDDER_MODEL", "google/siglip2-base-patch16-224")
        return SigLIP2DenseEmbedder(model_name=model_name)
    return DefaultDenseEmbedder(dimension=768)


def _flag_on(name: str) -> bool:
    return os.getenv(name, "0").lower() in ("1", "true", "yes")


def preload_models(orchestrator: "PipelineOrchestrator") -> bool:
    """
    Load heavy models once at server start so the first search/ingestion does not
    pay for it (~45 s for SigLIP2 on CPU). Only acts when USE_REAL_EMBEDDER=1.
    The orchestrator keeps using the same embedder instance whose model was loaded.
    Returns True when a model was loaded.
    """
    if not _flag_on("USE_REAL_EMBEDDER"):
        return False
    from app.pipeline.ingestion.embedder import SigLIP2DenseEmbedder

    if not isinstance(orchestrator.embedder, SigLIP2DenseEmbedder):
        orchestrator.embedder = get_default_embedder_stage()
    t0 = time.perf_counter()
    orchestrator.embedder.load()
    logger.info(f"[Startup] Preloaded SigLIP2 embedder '{orchestrator.embedder.model_name}' in {time.perf_counter() - t0:.1f}s.")
    return True


def get_default_verifier_stage() -> BaseVLMVerifier:
    """Instantiate VLM Verifier stage based on USE_REAL_VERIFIER env flag."""
    if os.getenv("USE_REAL_VERIFIER", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.retrieval.verifier import FastVLMVerifier
        return FastVLMVerifier()
    return DefaultVLMVerifier()


# Search verification runs in rounds. Each round sends up to SEARCH_VERIFY_BATCH_SIZE
# ranked candidates (never fewer than the request's max_results) to the verifier in one
# request; when it rejects all of them, the next batch is verified, for at most
# SEARCH_MAX_VERIFY_ROUNDS rounds in total (1 = no retry round). Both are env-overridable.
SEARCH_VERIFY_BATCH_SIZE = 10
SEARCH_MAX_VERIFY_ROUNDS = 2


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, default)))
    except ValueError:
        return default


def _search_max_verify_rounds() -> int:
    return _env_int("SEARCH_MAX_VERIFY_ROUNDS", SEARCH_MAX_VERIFY_ROUNDS)


def _search_verify_batch_size(max_results: int) -> int:
    return max(max_results, _env_int("SEARCH_VERIFY_BATCH_SIZE", SEARCH_VERIFY_BATCH_SIZE))


# A segment whose keyframe dHash64 is within this many bits of the previous segment's
# is the same slide shown again: its OCR + figure results are copied instead of
# re-running PP-StructureV3. Override with OCR_REUSE_MAX_HAMMING (negative disables).
OCR_REUSE_MAX_HAMMING = 4


def _ocr_reuse_max_hamming() -> int:
    try:
        return int(os.getenv("OCR_REUSE_MAX_HAMMING", OCR_REUSE_MAX_HAMMING))
    except ValueError:
        return OCR_REUSE_MAX_HAMMING


def plan_ocr_reuse(keyframe_hashes: List[Optional[str]], max_bits: Optional[int] = None) -> List[Optional[int]]:
    """
    For each segment, the index of an earlier segment whose OCR/figure results can be
    reused (the previous segment, when the two keyframe hashes are within max_bits),
    else None. Hashes that are not hex dHashes (e.g. mock "hash_vid_001") never match.
    """
    limit = _ocr_reuse_max_hamming() if max_bits is None else max_bits
    plan: List[Optional[int]] = [None] * len(keyframe_hashes)
    if limit < 0:
        return plan
    for i in range(1, len(keyframe_hashes)):
        prev, cur = keyframe_hashes[i - 1], keyframe_hashes[i]
        if not prev or not cur:
            continue
        try:
            close = _hamming(prev, cur) <= limit
        except (ValueError, TypeError):
            continue
        if close:
            plan[i] = plan[i - 1] if plan[i - 1] is not None else i - 1
    return plan


def segment_formulas(ocr_blocks: Any) -> List[str]:
    """LaTeX strings of a segment's formula blocks (OCRBlockRecord objects, dicts, or their JSON)."""
    if isinstance(ocr_blocks, str):
        try:
            ocr_blocks = json.loads(ocr_blocks or "[]")
        except Exception:
            return []
    formulas: List[str] = []
    for b in ocr_blocks or []:
        is_formula = b.get("is_formula") if isinstance(b, dict) else getattr(b, "is_formula", False)
        latex = b.get("latex") if isinstance(b, dict) else getattr(b, "latex", None)
        if is_formula and latex:
            formulas.append(str(latex))
    return formulas


def build_segment_index_text(
    ocr_text: str,
    asr_text: str,
    figure_types: List[str],
    slide_index: int,
    formulas: Optional[List[str]] = None,
) -> str:
    """Text stored in the BM25 index / embedded for one segment (shared by ingestion and reindex).

    Formulas recognised on the slide (LaTeX) are added as plain words (e.g. "beta 1 frac")
    so keyword search can match them; the slide's OCR text excludes them.
    """
    formula_text = formula_search_text(formulas or [])
    combined_text = " ".join(t for t in (ocr_text or "", formula_text, asr_text or "") if t).strip()
    if combined_text:
        return combined_text
    if figure_types:
        return f"Slide {slide_index}: {', '.join(figure_types)}"
    return f"Slide {slide_index}: visual figure / diagram"


VIDEO_DELETED_REASON = "Video was deleted during ingestion; job cancelled."


class IngestionCancelled(Exception):
    """The video row disappeared while its ingestion job was running."""


def _video_exists(db_factory: Callable[[], Session], video_id: str) -> bool:
    """Fresh-session check, so it sees deletes committed by other requests."""
    s = db_factory()
    try:
        return s.query(VideoModel.id).filter(VideoModel.id == video_id).first() is not None
    finally:
        s.close()


def _run_in_worker_thread(coro_fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Executes an async stage process coroutine in an isolated thread worker with its own event loop."""
    return asyncio.run(coro_fn(*args, **kwargs))


class PipelineOrchestrator:
    """
    Central orchestrator coordinating offline video ingestion and online query retrieval.
    Teammates can plug in their own custom stage implementations by injecting them
    at initialization.
    """

    def __init__(
        self,
        # Ingestion stages
        segmenter: Optional[BaseVisualSegmenter] = None,
        asr: Optional[BaseASREngine] = None,
        ocr: Optional[BaseOCREngine] = None,
        figures: Optional[BaseFigureDetector] = None,
        embedder: Optional[BaseDenseEmbedder] = None,
        # Retrieval stages
        intent_parser: Optional[BaseIntentParser] = None,
        lexical_search: Optional[LexicalSearchEngine] = None,
        dense_search: Optional[DenseVectorSearchEngine] = None,
        ranker: Optional[BaseScoreFusionRanker] = None,
        verifier: Optional[BaseVLMVerifier] = None,
    ):
        # Initialize pluggable ingestion stages
        self.segmenter = segmenter or get_default_segmenter_stage()
        self.asr = asr or get_default_asr_stage()
        self.ocr = ocr or get_default_ocr_stage()
        self.figures = figures or get_default_figures_stage()
        self.embedder = embedder or get_default_embedder_stage()

        # Initialize pluggable retrieval stages
        self.intent_parser = intent_parser or DefaultIntentParser()
        self.lexical_search = lexical_search or LexicalSearchEngine()
        self.dense_search = dense_search or DenseVectorSearchEngine()
        self.ranker = ranker or ReciprocalRankFusionRanker()
        self.verifier = verifier or get_default_verifier_stage()


    # -----------------------------------------------------------------------
    # Part 1: Offline Ingestion Pipeline Execution
    # -----------------------------------------------------------------------

    async def run_ingestion_pipeline(
        self,
        video_id: str,
        job_id: str,
        db_factory: Callable[[], Session] = SessionLocal,
    ) -> None:
        """
        Executes the end-to-end offline ingestion pipeline:
        1. Segmenting: Purely visual transition detection & keyframe extraction.
        2. Transcribing: Concurrently run speech recognition (ASR).
        3. OCR: Extract text and LaTeX equations on keyframe images.
        4. Figure Detection: Classify charts, diagrams, tables, and de-render.
        5. Embedding & Indexing: Dense text/image embeddings, FAISS and BM25 index build.
        6. Metadata Sync: Canonical metadata.json export and DB record update.
        """
        t0 = time.perf_counter()
        db = db_factory()
        job: Optional[JobModel] = None
        try:
            job = db.query(JobModel).filter(JobModel.id == job_id).first()
            video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
            if not job or not video:
                logger.warning(f"[Ingestion Aborted] Job '{job_id}' or Video '{video_id}' not found.")
                return

            video_path = resolve_stored_path(video.file_path, UPLOADS_DIR) or Path(video.file_path)
            keyframe_dir = KEYFRAMES_DIR / video_id
            logger.info(
                f"[Ingestion Start] Video: '{video_id}' ({video.title}), Job: '{job_id}', Source: '{video_path.name}'"
            )

            def _stop_if_video_deleted(next_stage: str) -> None:
                if not _video_exists(db_factory, video_id):
                    raise IngestionCancelled(f"Video '{video_id}' deleted before {next_stage}.")

            # Stage 1: Visual Slide Segmentation
            t_parallel = time.perf_counter()
            stage_timings: Dict[str, float] = {}
            job.status = "segmenting"
            job.progress_percent = 20
            job.detail_message = "Detecting visual scene boundaries and extracting slide keyframes..."
            db.commit()

            def _timed_stage(stage_key: str, coro_fn: Callable[..., Any], **kwargs: Any) -> Any:
                t_s = time.perf_counter()
                try:
                    return _run_in_worker_thread(coro_fn, **kwargs)
                finally:
                    stage_timings[stage_key] = time.perf_counter() - t_s

            segments_task = asyncio.to_thread(
                _timed_stage,
                "segmenter",
                self.segmenter.process,
                video_path=video_path,
                keyframe_dir=keyframe_dir,
                video_id=video_id,
            )

            # Stage 2: Audio Transcription (runs concurrently with video segmentation)
            job.status = "transcribing"
            job.progress_percent = 40
            job.detail_message = "Running speech-to-text recognition (ASR)..."
            db.commit()

            asr_task = asyncio.to_thread(
                _timed_stage,
                "asr",
                self.asr.process,
                audio_input=video_path,
            )

            logger.info(f"[Stages 1&2 Start] Running concurrent Visual Segmentation and ASR in background threadpool...")
            # Await both parallel stages
            segments, asr_result = await asyncio.gather(segments_task, asr_task)
            parallel_duration = time.perf_counter() - t_parallel
            logger.info(
                f"[Stages 1&2 Complete] Extracted {len(segments)} slide keyframes and {len(asr_result.words)} ASR words in {parallel_duration:.2f}s."
            )

            _stop_if_video_deleted("OCR")

            # Clear any existing segments for idempotency
            db.query(SegmentModel).filter(SegmentModel.video_id == video_id).delete()

            # Stages 3 & 4: OCR + figure detection, run back to back for each slide so the
            # PP-StructureV3 backends share one inference per keyframe (its cache holds the
            # result between the two calls). Running all OCR first and all figures after
            # would evict every entry before reuse and run inference twice per slide.
            t_ocr_figs = time.perf_counter()
            job.status = "ocr"
            job.progress_percent = 60
            job.detail_message = "Running OCR, formula parsing and figure detection on slide keyframes..."
            db.commit()

            reuse_plan = plan_ocr_reuse([seg.keyframe_hash for seg in segments])
            reused = sum(1 for src in reuse_plan if src is not None)
            logger.info(
                f"[Stages 3&4: OCR + Figures Start] Processing {len(segments) - reused} keyframes in worker thread "
                f"({reused} repeated slide(s) reuse the previous slide's OCR/figures; skipped {reused} OCR and {reused} figure call(s))..."
            )

            def _run_ocr_and_figures_batch():
                async def _inner():
                    ocr_out = []
                    figs_out = []
                    for i, seg in enumerate(segments):
                        src = reuse_plan[i]
                        if src is not None:
                            ocr_out.append(ocr_out[src].model_copy(deep=True))
                            figs_out.append([f.model_copy(deep=True) for f in figs_out[src]])
                            continue
                        _stop_if_video_deleted(f"OCR of slide {seg.index}")
                        ocr_out.append(
                            await self.ocr.process(keyframe_image=seg.keyframe_path, slide_index=seg.index)
                        )
                        _stop_if_video_deleted(f"figure detection of slide {seg.index}")
                        figs_out.append(
                            await self.figures.process(keyframe_image=seg.keyframe_path, slide_index=seg.index)
                        )
                    return ocr_out, figs_out
                return asyncio.run(_inner())

            ocr_results, figure_results = await asyncio.to_thread(_run_ocr_and_figures_batch)

            ocr_figs_duration = time.perf_counter() - t_ocr_figs
            total_blocks = sum(len(o.blocks) for o in ocr_results)
            total_figures = sum(len(f) for f in figure_results)
            logger.info(
                f"[Stages 3&4 Complete] Processed {len(segments)} slides in {ocr_figs_duration:.2f}s "
                f"({total_blocks} text blocks, {total_figures} figures)."
            )

            # Stage 5: Dense Embedding and Indexing
            _stop_if_video_deleted("indexing")
            t_index = time.perf_counter()
            job.status = "indexing"
            job.progress_percent = 95
            job.detail_message = "Computing dense embeddings and updating search indices..."
            db.commit()
            embed_dim = getattr(self.embedder, "dimension", 768)
            logger.info(f"[Stage 5/5: Indexing Start] Computing {embed_dim}-d multimodal embeddings for {len(segments)} slides in worker thread...")

            created_segments: List[SegmentModel] = []
            seg_ids: List[str] = []
            seg_texts: List[str] = []
            seg_ocr_texts: List[str] = []
            seg_asr_texts: List[str] = []

            for idx, seg in enumerate(segments):
                seg_id = generate_id("seg")
                ocr_item = ocr_results[idx]
                figs_item = figure_results[idx]

                # Map words within segment time window
                seg_words = [
                    w.model_dump()
                    for w in asr_result.words
                    if seg.start_time <= w.start <= seg.end_time
                ]
                # A slide with no speech in its window keeps an empty transcript (it must not
                # borrow the lecture's opening words, which would make it match their topic).
                seg_asr_text = " ".join(w["word"] for w in seg_words)

                # Convert models to JSON
                ocr_blocks_json = json.dumps([b.model_dump() for b in ocr_item.blocks])
                figures_json = json.dumps([f.model_dump() for f in figs_item])
                has_figures = len(figs_item) > 0

                db_seg = SegmentModel(
                    id=seg_id,
                    video_id=video_id,
                    segment_index=seg.index,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    keyframe_hash=seg.keyframe_hash,
                    # Stored relative to KEYFRAMES_DIR (portable across hosts).
                    keyframe_path=to_stored_path(seg.keyframe_path, KEYFRAMES_DIR) if seg.keyframe_path else None,
                    ocr_text=ocr_item.full_text,
                    ocr_json=ocr_blocks_json,
                    asr_transcript=seg_asr_text,
                    asr_words_json=json.dumps(seg_words),
                    has_figures=has_figures,
                    figures_json=figures_json,
                )
                db.add(db_seg)
                created_segments.append(db_seg)
                seg_ids.append(seg_id)
                seg_ocr_texts.append(ocr_item.full_text if ocr_item else "")
                seg_asr_texts.append(seg_asr_text or "")

                seg_texts.append(
                    build_segment_index_text(
                        ocr_item.full_text,
                        seg_asr_text,
                        [f.type.value if hasattr(f.type, "value") else str(f.type) for f in figs_item],
                        seg.index,
                        formulas=segment_formulas(ocr_item.blocks),
                    )
                )

            # Compute dense embeddings (multimodal text + keyframe image) and build indices in worker thread
            def _embed_and_index_batch():
                async def _inner():
                    embs = []
                    for s_idx, txt in enumerate(seg_texts):
                        kf_path = segments[s_idx].keyframe_path
                        rec = await self.embedder.process(
                            text=txt,
                            image=kf_path,
                            dimension=embed_dim,
                            ocr_text=seg_ocr_texts[s_idx],
                            asr_text=seg_asr_texts[s_idx],
                        )
                        embs.append(rec.embedding)
                    embeddings_matrix = np.array(embs, dtype=np.float32)
                    index_mgr = SearchIndexManager(index_name=video_id, embedding_dim=embed_dim)
                    # Old segments were deleted from SQLite above; drop their vectors too
                    # (also replaces a stale index built with another embedding dimension).
                    index_mgr.reset()
                    index_mgr.add_segments(segment_ids=seg_ids, texts=seg_texts, embeddings=embeddings_matrix)
                    return embs
                return asyncio.run(_inner())

            embeddings_list = await asyncio.to_thread(_embed_and_index_batch)
            index_duration = time.perf_counter() - t_index
            logger.info(
                f"[Stage 5 Complete] Built FAISS & BM25 search indices for {len(created_segments)} slides in {index_duration:.2f}s."
            )

            _stop_if_video_deleted("saving segments")

            # Update video metadata
            if not video.duration or video.duration == 0.0:
                video.duration = max((s.end_time for s in segments), default=len(created_segments) * 180.0)
            video.slide_count = len(created_segments)
            video.status = "ready"
            video.updated_at = datetime.now(timezone.utc)

            job.status = "completed"
            job.progress_percent = 100
            job.detail_message = "Video preprocessing and indexing completed successfully."
            job.finished_at = datetime.now(timezone.utc)
            db.commit()

            total_duration = time.perf_counter() - t0
            logger.info(
                f"[Ingestion Complete] Video '{video_id}' successfully ingested and indexed into {len(created_segments)} slides in {total_duration:.2f}s."
            )
            seg_t = stage_timings.get("segmenter", 0.0)
            asr_t = stage_timings.get("asr", 0.0)
            mins, secs = divmod(total_duration, 60)
            print(
                f"\n[Video Processing Timer] '{video.title}' ({video_id}) — "
                f"Total: {int(mins):02d}:{secs:05.2f} ({total_duration:.2f}s) | "
                f"Segment+ASR: {parallel_duration:.2f}s (seg {seg_t:.2f}s, asr {asr_t:.2f}s) | "
                f"OCR+Figures: {ocr_figs_duration:.2f}s | "
                f"Embed+Index: {index_duration:.2f}s | "
                f"Slides: {len(created_segments)}\n",
                flush=True,
            )

            # Automatically export canonical metadata.json
            try:
                MetadataService.export_canonical_metadata(db=db, video_id=video.id)
                logger.info(f"[Metadata Export] Canonical metadata exported for video '{video.id}'.")
            except Exception as meta_exc:
                logger.warning(f"[Metadata Export Warning] Failed to export canonical metadata for '{video.id}': {meta_exc}")

        except Exception as exc:
            db.rollback()
            if isinstance(exc, IngestionCancelled) or not self._video_exists_safe(db_factory, video_id):
                # Deleted mid-run (an OCR FileNotFoundError, FK error or stale-row error
                # after the delete all land here): end quietly instead of crashing.
                self._finish_cancelled_ingestion(db, video_id, job_id, exc)
                return
            logger.error(
                f"[Ingestion Failed] Video '{video_id}', Job '{job_id}' encountered exception: {exc}",
                exc_info=True,
            )
            if job:
                job.status = "failed"
                job.error = str(exc)
                db.commit()
            raise
        finally:
            db.close()

    @staticmethod
    def _video_exists_safe(db_factory: Callable[[], Session], video_id: str) -> bool:
        try:
            return _video_exists(db_factory, video_id)
        except Exception:
            return True  # cannot tell: treat as a normal failure

    @staticmethod
    def _finish_cancelled_ingestion(db: Session, video_id: str, job_id: str, exc: Exception) -> None:
        logger.info(f"[Ingestion Cancelled] Video '{video_id}', Job '{job_id}': video deleted mid-run ({type(exc).__name__}: {exc}).")
        # Stages may have recreated these after delete_video removed them.
        for leftover in (KEYFRAMES_DIR / video_id, INDICES_DIR / video_id):
            shutil.rmtree(leftover, ignore_errors=True)
        try:
            job = db.query(JobModel).filter(JobModel.id == job_id).first()
            if job:  # usually cascaded away together with the video
                job.status = "failed"
                job.error = VIDEO_DELETED_REASON
                job.detail_message = VIDEO_DELETED_REASON
                job.finished_at = datetime.now(timezone.utc)
                db.commit()
        except Exception as job_exc:
            db.rollback()
            logger.warning(f"[Ingestion Cancelled] Could not update job '{job_id}': {job_exc}")

    async def reindex_video(self, db: Session, video_id: str) -> Dict[str, Any]:
        """
        Rebuild the FAISS + BM25 indices of an already-ingested video from the segment
        OCR/ASR text stored in SQLite, using the current embedder (no segmentation,
        ASR or OCR is re-run). Used to migrate pre-SigLIP2 384-d indices to 768-d.
        Raises LookupError if the video does not exist.
        """
        video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
        if not video:
            raise LookupError(video_id)

        segments = (
            db.query(SegmentModel)
            .filter(SegmentModel.video_id == video_id)
            .order_by(SegmentModel.start_time)
            .all()
        )
        embed_dim = getattr(self.embedder, "dimension", 768)
        index_mgr = SearchIndexManager(index_name=video_id, embedding_dim=embed_dim)
        previous_dim = index_mgr.stored_dim if index_mgr.faiss_index.ntotal else None

        seg_ids: List[str] = []
        texts: List[str] = []
        embs: List[List[float]] = []
        for seg in segments:
            fig_types: List[str] = []
            try:
                fig_types = [f.get("type", "") for f in json.loads(seg.figures_json or "[]") if isinstance(f, dict)]
            except Exception:
                pass
            text = build_segment_index_text(
                seg.ocr_text, seg.asr_transcript, fig_types, seg.segment_index, formulas=segment_formulas(seg.ocr_json)
            )
            kf_resolved = resolve_stored_path(seg.keyframe_path, KEYFRAMES_DIR)
            kf_path = str(kf_resolved) if kf_resolved is not None and kf_resolved.exists() else None
            rec = await self.embedder.process(
                text=text,
                image=kf_path,
                dimension=embed_dim,
                ocr_text=seg.ocr_text or "",
                asr_text=seg.asr_transcript or "",
            )
            seg_ids.append(seg.id)
            texts.append(text)
            embs.append(rec.embedding)

        index_mgr.reset()
        if seg_ids:
            index_mgr.add_segments(seg_ids, texts, np.array(embs, dtype=np.float32))
        else:
            index_mgr.save()

        logger.info(
            f"[Reindex] Video '{video_id}': rebuilt {len(seg_ids)} segment(s) "
            f"({previous_dim or 'empty'}-d -> {embed_dim}-d)."
        )
        return {
            "video_id": video_id,
            "segments_indexed": len(seg_ids),
            "previous_embedding_dim": previous_dim,
            "embedding_dim": embed_dim,
        }

    # -----------------------------------------------------------------------
    # Part 2: Online Retrieval Pipeline Execution
    # -----------------------------------------------------------------------

    async def execute_search(self, db: Session, req: SearchRequest) -> SearchResponse:
        """
        Executes the online retrieval pipeline:
        1. Prompt Intent Parsing (natural language to structured schema).
        2. Lexical and Dense Vector Candidate Retrieval across target videos.
        3. Multimodal Score Fusion and Ranker.
        4. VLM Visual Verifier for top candidates.
        """
        t_search_start = time.perf_counter()
        logger.info(
            f"[Search Request] Prompt: '{req.query}' | Target: {req.target.describe()} | "
            f"max_results={req.max_results} | min_conf={req.min_confidence} | vlm={req.enable_vlm_verification}"
        )

        # Step 1: Parse natural language prompt
        query_schema = await self.intent_parser.process(raw_prompt=req.query)
        logger.info(
            f"[Intent Parsed] Topic: '{query_schema.topic}' | FigureType: {query_schema.figure_type} | "
            f"On-screen: '{query_schema.on_screen_text}' | Temporal: {query_schema.temporal}"
        )

        # Collect target video IDs
        video_ids: List[str] = []
        if req.target.type == "video":
            video = db.query(VideoModel).filter(VideoModel.id == req.target.id).first()
            if video:
                video_ids.append(video.id)
        elif req.target.type == "videos":
            wanted = list(dict.fromkeys(req.target.ids or []))  # de-duplicate, keep order
            found = {
                row.id
                for row in db.query(VideoModel.id).filter(VideoModel.id.in_(wanted)).all()
            }
            video_ids.extend(v for v in wanted if v in found)
        elif req.target.type == "corpus":
            corpus = db.query(CorpusModel).filter(CorpusModel.id == req.target.id).first()
            if corpus:
                video_ids.extend([v.id for v in corpus.videos])

        if not video_ids:
            logger.warning(f"[Search Aborted] No target videos found matching {req.target.describe()}.")
            return SearchResponse(
                query=req.query,
                parsed_schema=query_schema,
                results_count=0,
                hits=[],
            )

        logger.info(f"[Search Targets] Querying {len(video_ids)} video index(es): {video_ids}")

        # Step 2: Retrieve candidates via Lexical & Vector search engines
        t_retrieval = time.perf_counter()
        all_lexical_hits = []
        all_dense_hits = []

        # With verification on, retrieve and rank enough candidates for every round
        # (round k verifies ranked candidates k*batch_size .. (k+1)*batch_size - 1).
        verifying = bool(req.enable_vlm_verification and self.verifier is not None)
        max_rounds = _search_max_verify_rounds() if verifying else 1
        batch_size = _search_verify_batch_size(req.max_results) if verifying else req.max_results
        pool_size = batch_size * max_rounds

        # Dense query vector generated from embedder stage
        query_text = query_schema.topic or req.query
        embed_dim = getattr(self.embedder, "dimension", 768)
        # The embedder (a SigLIP2 forward pass) and the index loads below are blocking;
        # run them in worker threads so a search does not stall the server's event loop.
        emb_record = await asyncio.to_thread(
            _run_in_worker_thread, self.embedder.process, text=query_text, dimension=embed_dim
        )
        query_vec = np.array(emb_record.embedding, dtype=np.float32)

        def _retrieve_all():
            async def _inner():
                lex, dense = [], []
                for vid in video_ids:
                    lex.extend(await self.lexical_search.process(query=req.query, video_id=vid, top_k=pool_size))
                    dense.extend(await self.dense_search.process(query_vector=query_vec, video_id=vid, top_k=pool_size))
                return lex, dense
            return asyncio.run(_inner())

        lexical_hits, dense_hits = await asyncio.to_thread(_retrieve_all)
        all_lexical_hits.extend(lexical_hits)
        all_dense_hits.extend(dense_hits)

        if query_schema.temporal:
            allowed = self._segments_in_half(db, video_ids, query_schema.temporal)
            if allowed is not None:
                all_lexical_hits = [h for h in all_lexical_hits if h.segment_id in allowed]
                all_dense_hits = [h for h in all_dense_hits if h.segment_id in allowed]
                logger.info(
                    f"[Temporal Filter] Kept candidates in the {query_schema.temporal} of their video "
                    f"({len(allowed)} segment(s) eligible)."
                )

        retrieval_ms = (time.perf_counter() - t_retrieval) * 1000
        logger.info(
            f"[Retrieval Pool] Generated {len(all_lexical_hits)} lexical hits and {len(all_dense_hits)} dense hits in {retrieval_ms:.2f}ms."
        )

        # Step 3: Multimodal score fusion and ranking with figure type boost
        # Candidate text (OCR + ASR + figure types) feeds the ranker's content-word
        # relevance gate; figure types also feed the figure-type boost.
        segment_figures_map: Dict[str, List[str]] = {}
        segment_texts_map: Dict[str, str] = {}
        segment_ocr_map: Dict[str, str] = {}
        segment_asr_map: Dict[str, str] = {}
        segment_formula_map: Dict[str, str] = {}
        all_cand_seg_ids = list({h.segment_id for h in all_lexical_hits + all_dense_hits})
        if all_cand_seg_ids:
            seg_rows = (
                db.query(
                    SegmentModel.id,
                    SegmentModel.ocr_text,
                    SegmentModel.asr_transcript,
                    SegmentModel.figures_json,
                    SegmentModel.ocr_json,
                )
                .filter(SegmentModel.id.in_(all_cand_seg_ids))
                .all()
            )
            for s_id, ocr_txt, asr_txt, f_json, o_json in seg_rows:
                fig_types: List[str] = []
                if f_json:
                    try:
                        fig_types = [
                            f.get("type", "").lower() for f in json.loads(f_json) if isinstance(f, dict)
                        ]
                    except Exception:
                        pass
                formula_txt = formula_search_text(segment_formulas(o_json))
                segment_figures_map[s_id] = fig_types
                segment_ocr_map[s_id] = ocr_txt or ""
                segment_asr_map[s_id] = asr_txt or ""
                segment_formula_map[s_id] = formula_txt
                segment_texts_map[s_id] = " ".join(
                    [ocr_txt or "", formula_txt, asr_txt or "", *fig_types]
                )

        candidates = await self.ranker.process(
            lexical_scores=all_lexical_hits,
            dense_scores=all_dense_hits,
            query_schema=query_schema,
            min_confidence=req.min_confidence,
            max_results=pool_size,
            segment_figures_map=segment_figures_map,
            segment_texts_map=segment_texts_map,
            segment_ocr_map=segment_ocr_map,
            segment_asr_map=segment_asr_map,
            segment_formula_map=segment_formula_map,
        )

        if not candidates:
            search_ms = (time.perf_counter() - t_search_start) * 1000
            logger.info(f"[Search Complete] 0 candidates met confidence threshold {req.min_confidence} ({search_ms:.2f}ms).")
            return SearchResponse(
                query=req.query,
                parsed_schema=query_schema,
                results_count=0,
                hits=[],
            )

        logger.info(
            f"[Fusion & Ranker] Ranked {len(candidates)} candidate(s); verifying up to {batch_size} "
            f"per round, at most {max_rounds} round(s)."
        )

        # Step 4: VLM Visual Verification & Hit Construction, in rounds.
        # Round 1 verifies the top `batch_size` candidates. When it yields no hit, the next
        # `batch_size` candidates in the ranked list are verified, up to `max_rounds` rounds.
        # At most `max_results` hits are returned, in ranked order.
        hits: List[SearchHit] = []
        rounds_run = 0
        for round_idx in range(max_rounds):
            batch = candidates[round_idx * batch_size:(round_idx + 1) * batch_size]
            if not batch:
                break
            rounds_run += 1
            hits = (await self._verify_candidates(db, req, batch))[:req.max_results]
            if hits:
                break
            if round_idx + 1 < max_rounds and len(candidates) > (round_idx + 1) * batch_size:
                logger.info(
                    f"[Verify Round {round_idx + 1}/{max_rounds}] No candidate verified; "
                    f"trying the next {batch_size} ranked candidate(s)."
                )

        search_duration_ms = (time.perf_counter() - t_search_start) * 1000
        logger.info(
            f"[Search Complete] Returning {len(hits)} verified hit(s) after {rounds_run} verification round(s) "
            f"in {search_duration_ms:.2f}ms for prompt: '{req.query}'"
        )
        return SearchResponse(
            query=req.query,
            parsed_schema=query_schema,
            results_count=len(hits),
            hits=hits,
        )

    @staticmethod
    def _segments_in_half(db: Session, video_ids: List[str], half: str) -> Optional[set]:
        """Ids of segments whose midpoint lies in the requested half of their video.

        A video with an unknown duration falls back to its last segment's end time;
        if that is unknown too, all of its segments stay eligible.
        """
        rows = (
            db.query(SegmentModel.id, SegmentModel.video_id, SegmentModel.start_time, SegmentModel.end_time)
            .filter(SegmentModel.video_id.in_(video_ids))
            .all()
        )
        durations = {
            vid: dur or 0.0
            for vid, dur in db.query(VideoModel.id, VideoModel.duration).filter(VideoModel.id.in_(video_ids)).all()
        }
        last_end: Dict[str, float] = {}
        for _, vid, _, end in rows:
            last_end[vid] = max(last_end.get(vid, 0.0), end or 0.0)

        allowed = set()
        for seg_id, vid, start, end in rows:
            total = durations.get(vid) or last_end.get(vid) or 0.0
            if total <= 0:
                allowed.add(seg_id)
                continue
            midpoint = ((start or 0.0) + (end if end is not None else start or 0.0)) / 2.0
            in_first = midpoint < total / 2.0
            if in_first == (half == "first half"):
                allowed.add(seg_id)
        return allowed

    async def _verify_candidates(self, db: Session, req: SearchRequest, candidates) -> List[SearchHit]:
        """Verify one round of candidates and build the hits that pass verification and the cutoff."""
        cand_segs = []
        for cand in candidates:
            seg = db.query(SegmentModel).filter(SegmentModel.id == cand.segment_id).first()
            if seg:
                cand_segs.append((cand, seg))

        vlm_results: List[Optional[VLMVerificationRecord]] = [None] * len(cand_segs)
        if req.enable_vlm_verification and self.verifier is not None and cand_segs:
            items = [
                VerificationItem(
                    keyframe_image=str(resolve_stored_path(seg.keyframe_path, KEYFRAMES_DIR) or ""),
                    ocr_context=seg.ocr_text or "",
                    asr_context=seg.asr_transcript or "",
                )
                for _, seg in cand_segs
            ]
            if isinstance(self.verifier, BaseVLMVerifier):
                # One call for all candidates (a single API request for API-backed verifiers).
                vlm_results = list(await self.verifier.process_batch(items, req.query))
            else:
                vlm_results = [
                    await self.verifier.process(
                        keyframe_image=it.keyframe_image,
                        raw_prompt=req.query,
                        ocr_context=it.ocr_context,
                        asr_context=it.asr_context,
                    )
                    for it in items
                ]

        hits: List[SearchHit] = []
        for (cand, seg), vlm_res in zip(cand_segs, vlm_results):
            reason = f"Matched via {', '.join(m.value.upper() for m in cand.matched_modalities)} search."
            final_conf = cand.confidence

            if vlm_res is not None:
                if not vlm_res.is_verified:
                    logger.info(f"[Verifier Rejected] Candidate '{cand.segment_id}' rejected by verifier: {vlm_res.reason}")
                    continue
                reason = vlm_res.reason
                final_conf = round((cand.confidence + vlm_res.adjusted_confidence) / 2.0, 4)

            if final_conf < req.min_confidence:
                logger.info(f"[Confidence Cutoff] Candidate '{cand.segment_id}' confidence {final_conf} < min {req.min_confidence}")
                continue

            # Slide and speech snippets
            slide_snippet = seg.ocr_text[:120] if seg.ocr_text else None
            speech_snippet = seg.asr_transcript[:120] if seg.asr_transcript else None

            keyframe_url = f"/api/v1/media/keyframes/{seg.video_id}/{seg.id}.jpg"
            video_rec = seg.video

            hits.append(
                SearchHit(
                    hit_rank=len(hits) + 1,
                    video_id=seg.video_id,
                    video_title=video_rec.title if video_rec else "Untitled Video",
                    segment_id=seg.id,
                    timestamp=seg.start_time,
                    end_timestamp=seg.end_time,
                    confidence=final_conf,
                    reason=reason,
                    matched_modalities=cand.matched_modalities,
                    keyframe_thumbnail_url=keyframe_url,
                    slide_snippet=slide_snippet,
                    speech_snippet=speech_snippet,
                )
            )
        return hits


# Global default instance of the orchestrator
default_orchestrator = PipelineOrchestrator()
