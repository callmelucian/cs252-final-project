"""
Pipeline Orchestrator for the CS252 Lecture Navigation System.
Coordinates the offline ingestion pipeline and the online retrieval pipeline.
Conforms to ADR: pipeline-model-io-specification.md.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import functools
import inspect
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import shutil
import threading
import time
from typing import List, Optional, Callable, Dict, Any, Set, Tuple
import weakref
import numpy as np
from sqlalchemy.orm import Session

logger = logging.getLogger("app.pipeline.orchestrator")

from app.core.database import SessionLocal, KEYFRAMES_DIR, INDICES_DIR, UPLOADS_DIR
from app.core.paths import resolve_stored_path, to_stored_path
from app.core.hardware import ThreadBudget, apply_process_wide, default_effort, thread_budget
from app.core.search_index import SearchIndexManager
from app.models.db_models import VideoModel, SegmentModel, JobModel, CorpusModel, generate_id
from app.schemas.search import (
    SearchRequest,
    SearchResponse,
    SearchHit,
    SearchModality,
)
from app.services.metadata_service import MetadataService
from app.services.index_state import indexed_modalities, is_partial, is_searchable, search_warnings
from app.pipeline.progress import (
    StageTracker, FAILED, SEGMENTING, VISUAL_INDEXING, TRANSCRIBING, OCR, FINALIZING,
)

# Ingestion stages
from app.pipeline.ingestion.segmenter import BaseVisualSegmenter, DefaultVisualSegmenter, _hamming
from app.pipeline.ingestion.asr import BaseASREngine, DefaultASREngine
from app.pipeline.ingestion.ocr import BaseOCREngine, DefaultOCREngine, formula_search_text
from app.pipeline.ingestion.figures import BaseFigureDetector, DefaultFigureDetector
from app.pipeline.ingestion.chart_figures import figure_search_text
from app.pipeline.ingestion.embedder import BaseDenseEmbedder, DefaultDenseEmbedder, fuse_unit_vectors

# Retrieval stages
from app.pipeline.retrieval.intent_parser import BaseIntentParser, DefaultIntentParser
from app.pipeline.retrieval.retrievers import LexicalSearchEngine, DenseVectorSearchEngine
from app.pipeline.retrieval.ranker import BaseScoreFusionRanker, ReciprocalRankFusionRanker
from app.pipeline.retrieval.claude_verifier import ClaudeVerifier
from app.pipeline.retrieval.hf_reranker import HuggingFaceRerankVerifier
from app.pipeline.retrieval.providers import select_verifier
from app.pipeline.retrieval.verifier import BaseVLMVerifier, DefaultVLMVerifier, VerificationItem
from app.schemas.pipeline import VLMVerificationRecord
from app.schemas.common import TERMINAL_JOB_STATUSES


def get_default_segmenter_stage() -> BaseVisualSegmenter:
    """Instantiate Segmenter based on USE_REAL_SEGMENTER and SEGMENTER_BACKEND env flags.

    SEGMENTER_BACKEND=fast (default) uses FastVisualSegmenter; =pyscenedetect keeps the
    PySceneDetect ContentDetector segmenter.
    """
    if os.getenv("USE_REAL_SEGMENTER", "0").lower() in ("1", "true", "yes"):
        backend = os.getenv("SEGMENTER_BACKEND", "fast").strip().lower()
        if backend == "pyscenedetect":
            from app.pipeline.ingestion.segmenter import PySceneDetectVisualSegmenter
            return PySceneDetectVisualSegmenter()
        if backend != "fast":
            logger.warning(f"[Segmenter] Unknown SEGMENTER_BACKEND={backend!r}; using 'fast'.")
        from app.pipeline.ingestion.segmenter import FastVisualSegmenter
        return FastVisualSegmenter()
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
    """Instantiate Figure detector stage based on USE_REAL_OCR, wrapped with the team's
    chart_processor (layout detection + optional chart reading) when USE_CHART_PROCESSOR=1."""
    base: BaseFigureDetector
    if os.getenv("USE_REAL_OCR", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.figures import PPStructureV3FigureDetector
        base = PPStructureV3FigureDetector()
    else:
        base = DefaultFigureDetector()
    if os.getenv("USE_CHART_PROCESSOR", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.chart_figures import ChartProcessorFigureDetector
        return ChartProcessorFigureDetector(base=base)
    return base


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


def preload_ingestion_models(orchestrator: "PipelineOrchestrator") -> List[str]:
    """
    Load the OCR (PP-StructureV3) and ASR (faster-whisper) models at server start so the
    first upload does not wait for them (~15-40 s each on CPU). Runs in the background
    from the app lifespan; a job that starts meanwhile waits on the engines' load locks
    instead of loading a second copy.

    Models are loaded with the thread budget of the default effort level, which is what
    a job at that level asks for, so its first use does not reload them. Only real engines
    are preloaded (USE_REAL_OCR / USE_REAL_ASR); PRELOAD_INGESTION_MODELS=0 turns it off.
    Returns the names of the stages that were loaded.
    """
    if os.getenv("PRELOAD_INGESTION_MODELS", "1").strip().lower() in ("0", "false", "no", "off"):
        return []
    budget = thread_budget(default_effort())
    loaded: List[str] = []

    from app.pipeline.ingestion.ocr import PPStructureV3OCREngine, _PPStructureV3Singleton

    if isinstance(orchestrator.ocr, PPStructureV3OCREngine):
        t0 = time.perf_counter()
        try:
            _PPStructureV3Singleton.get_engine(
                formula_model=orchestrator.ocr.formula_model,
                device=orchestrator.ocr.device,
                cpu_threads=budget.ocr,
            )
            loaded.append("ocr")
            logger.info(f"[Startup] Preloaded PP-StructureV3 OCR in {time.perf_counter() - t0:.1f}s.")
        except Exception as exc:  # the first job loads it instead
            logger.warning(f"[Startup] OCR preload failed, will load on first use: {exc}")

    from app.pipeline.ingestion.asr import FasterWhisperASREngine

    if isinstance(orchestrator.asr, FasterWhisperASREngine):
        t0 = time.perf_counter()
        try:
            orchestrator.asr._ensure_model(budget.asr)
            loaded.append("asr")
            logger.info(
                f"[Startup] Preloaded faster-whisper '{orchestrator.asr._model_size}' in {time.perf_counter() - t0:.1f}s."
            )
        except Exception as exc:
            logger.warning(f"[Startup] ASR preload failed, will load on first use: {exc}")
    return loaded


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


# A segment whose keyframe dHash64 is within this many bits of an earlier slide's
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
    For each segment, the index of an earlier OCR'd ("canonical") segment whose OCR/figure
    results can be reused, else None. The closest canonical slide within max_bits Hamming
    distance wins, ties going to the most recent one, so a slide shown again later (A -> B -> A)
    is not OCR'd twice. Reused segments never become canonical, so small differences cannot
    drift along a chain. Hashes that are not hex dHashes (e.g. mock "hash_vid_001") never match.
    """
    limit = _ocr_reuse_max_hamming() if max_bits is None else max_bits
    plan: List[Optional[int]] = [None] * len(keyframe_hashes)
    if limit < 0:
        return plan
    canonical: List[Tuple[int, str]] = []
    for i, cur in enumerate(keyframe_hashes):
        if not cur:
            continue
        best_idx: Optional[int] = None
        best_dist = limit + 1
        for src_idx, prev in reversed(canonical):
            try:
                dist = _hamming(prev, cur)
            except (ValueError, TypeError):
                continue
            if dist < best_dist:
                best_dist, best_idx = dist, src_idx
                if dist == 0:
                    break
        if best_idx is not None:
            plan[i] = best_idx
            continue
        try:
            int(cur, 16)
        except (ValueError, TypeError):
            continue
        canonical.append((i, cur))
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
    figure_texts: Optional[List[str]] = None,
) -> str:
    """Text stored in the BM25 index / embedded for one segment (shared by ingestion and reindex).

    Formulas recognised on the slide (LaTeX) are added as plain words (e.g. "beta 1 frac")
    so keyword search can match them; the slide's OCR text excludes them. Figure text read
    by chart_processor (titles, axes, series, summaries) is added after the slide text.
    """
    formula_text = formula_search_text(formulas or [])
    figure_text = " ".join(t for t in (figure_texts or []) if t)
    combined_text = " ".join(t for t in (ocr_text or "", formula_text, figure_text, asr_text or "") if t).strip()
    if combined_text:
        return combined_text
    if figure_types:
        return f"Slide {slide_index}: {', '.join(figure_types)}"
    return f"Slide {slide_index}: visual figure / diagram"


# Partial OCR results are published every N slides or every S seconds, whichever comes first.
OCR_PUBLISH_EVERY_SLIDES = 10
OCR_PUBLISH_EVERY_S = 60.0

COMPLETED_WITH_ERRORS = "completed_with_errors"


def _ocr_publish_every_slides() -> int:
    return _env_int("OCR_PUBLISH_EVERY_SLIDES", OCR_PUBLISH_EVERY_SLIDES)


def _ocr_publish_every_s() -> float:
    try:
        return max(0.0, float(os.getenv("OCR_PUBLISH_EVERY_S", OCR_PUBLISH_EVERY_S)))
    except ValueError:
        return OCR_PUBLISH_EVERY_S


def segment_words(asr_result: Any, start_time: float, end_time: float):
    """ASR words that start inside [start_time, end_time] (as dicts) and their text.

    A slide with no speech in its window keeps an empty transcript (it must not borrow
    the lecture's opening words, which would make it match their topic).
    """
    words = [w.model_dump() for w in asr_result.words if start_time <= w.start <= end_time]
    text = " ".join(w["word"] for w in words)
    return words, text


def _accepts_kwarg(fn: Callable[..., Any], name: str) -> bool:
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
    return name in params or any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values())


def _retrieve_exception(fut: "asyncio.Future") -> None:
    """Mark a background future's exception as retrieved (it is handled or superseded elsewhere)."""
    if not fut.cancelled():
        fut.exception()


class _IngestionState:
    """Results of one ingestion run, shared between the coroutine and stage worker threads."""

    def __init__(self, segments: List[Any]):
        n = len(segments)
        self.segments = segments
        self.seg_ids: List[str] = [generate_id("seg") for _ in range(n)]
        self.rows: List[SegmentModel] = []  # touched only by the ingestion coroutine
        self.img_vecs: List[Optional[List[float]]] = [None] * n
        self.text_vecs: Dict[int, Any] = {}  # i -> ((text, ocr, asr), vector)
        self.ocr: List[Any] = [None] * n
        self.figs: List[Any] = [None] * n
        self.ocr_done = 0
        self.asr: Any = None
        self.lock = threading.Lock()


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


# How many ingestion jobs run at once; later jobs wait in "queued" for a slot.
# Override with INGESTION_MAX_CONCURRENT_JOBS.
INGESTION_MAX_CONCURRENT_JOBS = 1
# Worker threads one job holds at its peak: ASR + (segmentation | image encoding | OCR) + index publish.
_THREADS_PER_JOB = 3
QUEUED_WAITING_MESSAGE = "Waiting for another lecture to finish indexing."


def _max_concurrent_jobs() -> int:
    return _env_int("INGESTION_MAX_CONCURRENT_JOBS", INGESTION_MAX_CONCURRENT_JOBS)


_ingestion_pool_lock = threading.Lock()
_ingestion_pool: Optional[Tuple[int, ThreadPoolExecutor]] = None


def _ingestion_executor() -> ThreadPoolExecutor:
    """Thread pool for ingestion stages, separate from the event loop's default executor.

    ASR and OCR hold a thread for the whole job. On the default executor (cpu_count + 4
    threads) a few concurrent jobs used it up, and searches, which need it for the query
    embedding and index loads, waited until a job finished.
    """
    global _ingestion_pool
    size = _THREADS_PER_JOB * _max_concurrent_jobs() + 1
    with _ingestion_pool_lock:
        if _ingestion_pool is None or _ingestion_pool[0] != size:
            # A pool replaced after a settings change finishes its running work on its own.
            _ingestion_pool = (size, ThreadPoolExecutor(max_workers=size, thread_name_prefix="ingestion"))
        return _ingestion_pool[1]


async def _in_ingestion_thread(coro_fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run an async stage coroutine in an ingestion worker thread (with its own event loop)."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        _ingestion_executor(), functools.partial(_run_in_worker_thread, coro_fn, *args, **kwargs)
    )


# One semaphore per event loop (the server has one; tests start a new loop per asyncio.run).
_job_slots_by_loop: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, Tuple[int, asyncio.Semaphore]]" = (
    weakref.WeakKeyDictionary()
)


def _job_slots() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    limit = _max_concurrent_jobs()
    entry = _job_slots_by_loop.get(loop)
    if entry is None or entry[0] != limit:
        entry = (limit, asyncio.Semaphore(limit))
        _job_slots_by_loop[loop] = entry
    return entry[1]


def _note_waiting_for_slot(db_factory: Callable[[], Session], job_id: str) -> None:
    db = db_factory()
    try:
        job = db.query(JobModel).filter(JobModel.id == job_id).first()
        if job is not None and job.status == "queued":
            job.detail_message = QUEUED_WAITING_MESSAGE
            db.commit()
    except Exception as exc:
        db.rollback()
        logger.debug(f"[Ingestion Queue] Could not update job '{job_id}': {exc}")
    finally:
        db.close()


def _remove_other_keyframes(keyframe_root: Path, keep: Path) -> None:
    """Delete a video's keyframes from earlier runs once this job's segments replaced them."""
    try:
        entries = list(keyframe_root.iterdir())
    except OSError:
        return
    for entry in entries:
        if entry == keep:
            continue
        try:
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink()
        except OSError as exc:
            logger.warning(f"[Keyframes] Could not remove old keyframe '{entry}': {exc}")


class ReindexInProgress(Exception):
    """Another reindex of the same video is still running."""


_reindex_guard = threading.Lock()
_reindexing: Set[str] = set()


INTERRUPTED_REASON = "Server restarted while this job was running; job cancelled. Reprocess the video to retry."


def fail_interrupted_jobs(db_factory: Callable[[], Session] = SessionLocal) -> int:
    """
    Called once at server start: jobs still queued or running were cut off by the
    previous shutdown (background tasks do not survive a restart). Marks them and
    their videos failed so the UI does not show them as processing forever.
    Returns the number of jobs marked failed.
    """
    db = db_factory()
    try:
        jobs = db.query(JobModel).filter(JobModel.status.notin_(TERMINAL_JOB_STATUSES)).all()
        now = datetime.now(timezone.utc)
        for job in jobs:
            job.status = "failed"
            job.error = INTERRUPTED_REASON
            job.detail_message = INTERRUPTED_REASON
            job.finished_at = now
            if job.video and job.video.status == "processing":
                job.video.status = "failed"
                job.video.updated_at = now

        # No job runs at startup, so a video still "processing" is stale (e.g. left by an
        # older version that failed the job but not the video): take the latest job's outcome.
        stale = db.query(VideoModel).filter(VideoModel.status == "processing").all()
        for video in stale:
            latest = max(video.jobs, key=lambda j: j.started_at or now, default=None)
            video.status = "ready" if latest is not None and latest.status in ("completed", COMPLETED_WITH_ERRORS) else "failed"
            video.updated_at = now
        db.commit()
        if jobs or stale:
            logger.warning(
                f"[Startup] Marked {len(jobs)} interrupted job(s) as failed; "
                f"resolved {len(stale)} video(s) stuck in 'processing'."
            )
        return len(jobs)
    finally:
        db.close()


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
        """Run one ingestion job once a job slot is free (INGESTION_MAX_CONCURRENT_JOBS).

        Until then the job stays "queued". A video deleted while its job waits is skipped.
        """
        slots = _job_slots()
        if slots.locked():
            _note_waiting_for_slot(db_factory, job_id)
            logger.info(f"[Ingestion Queue] Job '{job_id}' waits for a free slot.")
        async with slots:
            await self._run_ingestion(video_id, job_id, db_factory)

    async def _run_ingestion(
        self,
        video_id: str,
        job_id: str,
        db_factory: Callable[[], Session] = SessionLocal,
    ) -> None:
        """
        Progressive ingestion: the video becomes searchable after each stage, with
        whatever is indexed so far, and every stage reports live progress
        (job_stages rows, see app.pipeline.progress).

        ASR starts at once and runs alongside everything below.
        1. Segmenting: scene detection + keyframes. Segment rows are saved right away.
        2. Visual indexing: an image vector per keyframe -> index published (visual search).
        3. Transcribing: when ASR finishes, words are mapped to segments -> index published.
        4. OCR (+ figures, one pass per keyframe): published every OCR_PUBLISH_EVERY_SLIDES
           slides or OCR_PUBLISH_EVERY_S seconds.
        5. Finalizing: final fused index (identical to a non-progressive run), metadata export.

        Once segments exist, a failing ASR/OCR/visual stage no longer fails the job: the
        video stays searchable with what was indexed and the job ends as
        "completed_with_errors". A failure before that (e.g. segmentation) fails the job.
        """
        t0 = time.perf_counter()
        db = db_factory()
        job: Optional[JobModel] = None
        tracker: Optional[StageTracker] = None
        keyframe_root = KEYFRAMES_DIR / video_id
        # Each job writes its keyframes to its own folder. On a reprocess the previous run's
        # segments stay searchable with their own images until this job replaces them.
        keyframe_dir = keyframe_root / job_id
        segments_saved = False
        try:
            job = db.query(JobModel).filter(JobModel.id == job_id).first()
            video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
            if not job or not video:
                logger.warning(f"[Ingestion Aborted] Job '{job_id}' or Video '{video_id}' not found.")
                return

            video_path = resolve_stored_path(video.file_path, UPLOADS_DIR) or Path(video.file_path)
            embed_dim = getattr(self.embedder, "dimension", 768)
            logger.info(
                f"[Ingestion Start] Video: '{video_id}' ({video.title}), Job: '{job_id}', Source: '{video_path.name}'"
            )

            def _stop_if_video_deleted(next_stage: str) -> None:
                if not _video_exists(db_factory, video_id):
                    raise IngestionCancelled(f"Video '{video_id}' deleted before {next_stage}.")

            # Hardware effort level chosen for this job -> CPU threads per engine.
            budget = thread_budget(job.effort)
            apply_process_wide(budget)
            logger.info(f"[Hardware] Effort {budget.describe()}.")

            tracker = StageTracker(db_factory=db_factory, job_id=job_id)
            duration = float(video.duration or 0.0)
            tracker.start(TRANSCRIBING, total=duration or None, unit="s")
            tracker.start(SEGMENTING)
            tracker.flush(force=True)

            # ASR runs in the background from the start (audio only, independent of slides).
            asr_future = asyncio.ensure_future(
                _in_ingestion_thread(self._transcribe, video_path, tracker, budget)
            )
            asr_future.add_done_callback(_retrieve_exception)

            # Stage 1: segmentation. Segment rows are written immediately (no text yet).
            t_stage = time.perf_counter()
            segments = await self._await_flushing(
                _in_ingestion_thread(self._segment, video_path, keyframe_dir, video_id, tracker, budget),
                tracker,
            )
            tracker.finish(SEGMENTING, message=f"Found {len(segments)} slide(s)")
            logger.info(f"[Stage 1 Complete] Extracted {len(segments)} slide keyframes in {time.perf_counter() - t_stage:.2f}s.")

            _stop_if_video_deleted("saving segments")
            db.query(SegmentModel).filter(SegmentModel.video_id == video_id).delete()
            state = _IngestionState(segments)
            for seg, seg_id in zip(segments, state.seg_ids):
                row = SegmentModel(
                    id=seg_id,
                    video_id=video_id,
                    segment_index=seg.index,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    keyframe_hash=seg.keyframe_hash,
                    # Stored relative to KEYFRAMES_DIR (portable across hosts).
                    keyframe_path=to_stored_path(seg.keyframe_path, KEYFRAMES_DIR) if seg.keyframe_path else None,
                )
                db.add(row)
                state.rows.append(row)
            if not video.duration or video.duration == 0.0:
                video.duration = max((s.end_time for s in segments), default=len(segments) * 180.0)
            video.slide_count = len(segments)
            video.indexed_modalities = "[]"
            video.ocr_slides_indexed = 0
            db.commit()
            segments_saved = True
            _remove_other_keyframes(keyframe_root, keep=keyframe_dir)
            tracker.flush(force=True)

            # Stage 2: image vectors -> first searchable index (visual only).
            t_stage = time.perf_counter()
            tracker.start(VISUAL_INDEXING, total=len(segments), unit="slides")
            try:
                await self._await_flushing(
                    _in_ingestion_thread(self._encode_images, state, embed_dim, tracker),
                    tracker,
                )
            except IngestionCancelled:
                raise
            except Exception as exc:
                logger.warning(f"[Stage 2 Failed] Visual indexing of '{video_id}': {exc}", exc_info=True)
                tracker.finish(VISUAL_INDEXING, status=FAILED, error=str(exc))
            _stop_if_video_deleted("visual index publish")
            await self._publish(db, video, state, embed_dim, final=False)
            if tracker.status_of(VISUAL_INDEXING) == "running":
                tracker.finish(VISUAL_INDEXING)  # done once its index is published
            tracker.flush(force=True)
            logger.info(f"[Stage 2 Complete] Visual index published for {len(segments)} slides in {time.perf_counter() - t_stage:.2f}s.")

            # Stage 4: OCR + figures in the background; ASR may still be running.
            reuse_plan = plan_ocr_reuse([seg.keyframe_hash for seg in segments])
            reused = sum(1 for src in reuse_plan if src is not None)
            logger.info(
                f"[Stage 4: OCR Start] Running text/formula/figure extraction on {len(segments) - reused} keyframes in worker thread "
                f"({reused} repeated slide(s) reuse an earlier slide's OCR/figures; skipped {reused} OCR and {reused} figure call(s))..."
            )
            tracker.start(OCR, total=len(segments), unit="slides")
            ocr_future = asyncio.ensure_future(
                _in_ingestion_thread(
                    self._run_ocr_loop, state, reuse_plan, tracker,
                    lambda: _stop_if_video_deleted("figure detection"), budget,
                )
            )
            ocr_future.add_done_callback(_retrieve_exception)

            every_slides, every_s = _ocr_publish_every_slides(), _ocr_publish_every_s()
            published_ocr, last_publish = 0, time.monotonic()
            pending = {asr_future, ocr_future}
            while pending:
                done, pending = await asyncio.wait(pending, timeout=0.5)
                publish_now = False
                if asr_future in done:
                    publish_now |= self._collect_asr(asr_future, state, tracker, video_id)
                if ocr_future in done:
                    self._collect_ocr(ocr_future, state, tracker, video_id, db_factory)
                ocr_done = state.ocr_done
                if ocr_done > published_ocr and (
                    ocr_done - published_ocr >= every_slides or time.monotonic() - last_publish >= every_s
                ):
                    publish_now = True
                if publish_now and pending:  # once nothing is pending the final publish follows
                    _stop_if_video_deleted("partial index publish")
                    await self._publish(db, video, state, embed_dim, final=False)
                    published_ocr, last_publish = ocr_done, time.monotonic()
                    tracker.flush(force=True)
                else:
                    tracker.flush()

            # Stage 5: final index (same vectors/texts as a one-shot run).
            _stop_if_video_deleted("indexing")
            t_stage = time.perf_counter()
            tracker.start(FINALIZING)
            tracker.flush(force=True)
            await self._publish(db, video, state, embed_dim, final=True)
            tracker.finish(FINALIZING)
            logger.info(f"[Stage 5 Complete] Final FAISS & BM25 indices for {len(segments)} slides in {time.perf_counter() - t_stage:.2f}s.")

            _stop_if_video_deleted("saving segments")
            failed = tracker.failed_stages()
            video.status = "ready"
            video.updated_at = datetime.now(timezone.utc)
            job.status = COMPLETED_WITH_ERRORS if failed else "completed"
            job.progress_percent = 100
            job.error = "; ".join(f"{st.name} failed: {st.error}" for st in failed) or None
            job.detail_message = (
                "Indexed with errors; searchable with: " + (", ".join(json.loads(video.indexed_modalities or "[]")) or "nothing")
                if failed
                else "Video preprocessing and indexing completed successfully."
            )
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            tracker.flush(force=True, job_status=job.status)

            total_duration = time.perf_counter() - t0
            logger.info(
                f"[Ingestion Complete] Video '{video_id}' ingested into {len(segments)} slides in {total_duration:.2f}s"
                + (f" with failed stage(s): {', '.join(st.name for st in failed)}." if failed else ".")
            )
            mins, secs = divmod(total_duration, 60)
            print(
                f"\n[Video Processing Timer] '{video.title}' ({video_id}) — "
                f"Total: {int(mins):02d}:{secs:05.2f} ({total_duration:.2f}s) | "
                f"Effort: {budget.level.value} | Slides: {len(segments)}\n",
                flush=True,
            )

            try:
                MetadataService.export_canonical_metadata(db=db, video_id=video.id)
                logger.info(f"[Metadata Export] Canonical metadata exported for video '{video.id}'.")
            except Exception as meta_exc:
                logger.warning(f"[Metadata Export Warning] Failed to export canonical metadata for '{video.id}': {meta_exc}")

        except Exception as exc:
            db.rollback()
            if not segments_saved:
                # The previous segments (if any) are still in place and use their own images.
                shutil.rmtree(keyframe_dir, ignore_errors=True)
            if isinstance(exc, IngestionCancelled) or not self._video_exists_safe(db_factory, video_id):
                # Deleted mid-run (an OCR FileNotFoundError, FK error or stale-row error
                # after the delete all land here): end quietly instead of crashing.
                self._finish_cancelled_ingestion(db, video_id, job_id, exc)
                return
            logger.error(
                f"[Ingestion Failed] Video '{video_id}', Job '{job_id}' encountered exception: {exc}",
                exc_info=True,
            )
            if tracker is not None:
                tracker.fail_running(str(exc))
                tracker.flush(force=True, job_status="failed")
            self._mark_ingestion_failed(db, video_id, job, str(exc))
            raise
        finally:
            db.close()

    # ---- progressive ingestion helpers -------------------------------------------

    @staticmethod
    async def _await_flushing(awaitable, tracker: StageTracker, interval: float = 0.5):
        """Await a worker-thread stage while writing its progress to the DB."""
        fut = asyncio.ensure_future(awaitable)
        while True:
            done, _ = await asyncio.wait({fut}, timeout=interval)
            tracker.flush()
            if done:
                return fut.result()

    async def _segment(self, video_path: Path, keyframe_dir: Path, video_id: str, tracker: StageTracker,
                       budget: Optional[ThreadBudget] = None):
        kwargs: Dict[str, Any] = dict(video_path=video_path, keyframe_dir=keyframe_dir, video_id=video_id)
        if budget is not None and _accepts_kwarg(self.segmenter.process, "cpu_threads"):
            kwargs["cpu_threads"] = budget.video
        if _accepts_kwarg(self.segmenter.process, "progress_callback"):
            kwargs["progress_callback"] = lambda done, total=None, unit=None, message=None: tracker.update(
                SEGMENTING, done, total=total, unit=unit, message=message
            )
        return await self.segmenter.process(**kwargs)

    async def _transcribe(self, video_path: Path, tracker: StageTracker, budget: Optional[ThreadBudget] = None):
        kwargs: Dict[str, Any] = dict(audio_input=video_path)
        if budget is not None and _accepts_kwarg(self.asr.process, "cpu_threads"):
            kwargs["cpu_threads"] = budget.asr
        if _accepts_kwarg(self.asr.process, "progress_callback"):
            kwargs["progress_callback"] = lambda done, total=None: tracker.update(TRANSCRIBING, done, total=total, unit="s")
        return await self.asr.process(**kwargs)

    async def _encode_images(self, state: "_IngestionState", embed_dim: int, tracker: StageTracker) -> None:
        for i, seg in enumerate(state.segments):
            rec = await self.embedder.process(image=seg.keyframe_path, dimension=embed_dim)
            # Only a real image vector counts (SigLIP2 falls back to a text vector when the image fails).
            state.img_vecs[i] = rec.embedding if rec.target == "visual" else None
            tracker.update(VISUAL_INDEXING, i + 1)

    async def _run_ocr_loop(self, state: "_IngestionState", reuse_plan: List[Optional[int]],
                            tracker: StageTracker, check_deleted: Callable[[], None],
                            budget: Optional[ThreadBudget] = None) -> None:
        """OCR + figure detection per keyframe (one PP-StructureV3 pass serves both)."""
        ocr_kwargs: Dict[str, Any] = {}
        fig_kwargs: Dict[str, Any] = {}
        if budget is not None:
            if _accepts_kwarg(self.ocr.process, "cpu_threads"):
                ocr_kwargs["cpu_threads"] = budget.ocr
            if _accepts_kwarg(self.figures.process, "cpu_threads"):
                fig_kwargs["cpu_threads"] = budget.ocr
        for i, seg in enumerate(state.segments):
            src = reuse_plan[i]
            if src is not None:
                with state.lock:
                    ocr_res = state.ocr[src].model_copy(deep=True)
                    figs = [f.model_copy(deep=True) for f in state.figs[src]]
            else:
                check_deleted()
                ocr_res = await self.ocr.process(keyframe_image=seg.keyframe_path, slide_index=seg.index, **ocr_kwargs)
                check_deleted()
                figs = await self.figures.process(keyframe_image=seg.keyframe_path, slide_index=seg.index, **fig_kwargs)
            with state.lock:
                state.ocr[i], state.figs[i] = ocr_res, figs
                state.ocr_done += 1
                done = state.ocr_done
            tracker.update(OCR, done)

    @staticmethod
    def _collect_asr(fut, state: "_IngestionState", tracker: StageTracker, video_id: str) -> bool:
        """Store the ASR result (True: publish it) or record the ASR stage as failed."""
        try:
            result = fut.result()
        except Exception as exc:
            logger.warning(f"[Stage 3 Failed] ASR of '{video_id}': {exc}", exc_info=True)
            tracker.finish(TRANSCRIBING, status=FAILED, error=str(exc))
            return False
        with state.lock:
            state.asr = result
        tracker.finish(TRANSCRIBING, message=f"Transcribed {len(result.words)} word(s)")
        logger.info(f"[Stage 3 Complete] ASR produced {len(result.words)} words for '{video_id}'.")
        return True

    def _collect_ocr(self, fut, state: "_IngestionState", tracker: StageTracker, video_id: str,
                     db_factory: Callable[[], Session]) -> None:
        try:
            fut.result()
        except IngestionCancelled:
            raise
        except Exception as exc:
            if not self._video_exists_safe(db_factory, video_id):
                raise  # deleted mid-OCR: handled as a cancellation
            logger.warning(f"[Stage 4 Failed] OCR of '{video_id}' after {state.ocr_done} slide(s): {exc}", exc_info=True)
            tracker.finish(OCR, status=FAILED, error=str(exc))
            return
        total_blocks = sum(len(o.blocks) for o in state.ocr if o is not None)
        total_figures = sum(len(f) for f in state.figs if f is not None)
        tracker.finish(OCR, message=f"Read {total_blocks} text block(s), {total_figures} figure(s)")
        logger.info(
            f"[Stage 4 Complete] OCR/figures on {len(state.segments)} slides ({total_blocks} text blocks, {total_figures} figures)."
        )

    async def _publish(self, db: Session, video: VideoModel, state: "_IngestionState", embed_dim: int, final: bool) -> None:
        """Rebuild the video's index from everything available now and update its segment rows."""
        result = await _in_ingestion_thread(self._build_index, video.id, state, embed_dim, final)
        for row, fields in zip(state.rows, result["segments"]):
            for key, value in fields.items():
                setattr(row, key, value)
        video.index_version = result["version"]
        video.indexed_modalities = json.dumps(result["modalities"])
        video.ocr_slides_indexed = result["ocr_slides"]
        db.commit()
        logger.info(
            f"[Index Publish] Video '{video.id}' index v{result['version']} "
            f"({'final' if final else 'partial'}: {', '.join(result['modalities']) or 'nothing'}; "
            f"OCR {result['ocr_slides']}/{len(state.segments)} slides)."
        )

    def _fuse(self, image_vec, text_vec):
        if isinstance(self.embedder, BaseDenseEmbedder):
            return self.embedder.fuse_components(image_vec, text_vec)
        return fuse_unit_vectors(image_vec, text_vec)

    async def _build_index(self, video_id: str, state: "_IngestionState", embed_dim: int, final: bool) -> Dict[str, Any]:
        with state.lock:
            ocr_list, figs_list, asr = list(state.ocr), list(state.figs), state.asr

        texts: List[str] = []
        vectors: List[List[float]] = []
        seg_fields: List[Dict[str, Any]] = []
        for i, seg in enumerate(state.segments):
            ocr_item, figs = ocr_list[i], figs_list[i]
            ocr_text = ocr_item.full_text if ocr_item is not None else ""
            seg_words, seg_asr_text = segment_words(asr, seg.start_time, seg.end_time) if asr is not None else ([], "")
            fig_types = [f.type.value if hasattr(f.type, "value") else str(f.type) for f in (figs or [])]

            # A slide with neither OCR nor speech yet is indexed by its image only.
            if final or ocr_item is not None or seg_asr_text:
                text = build_segment_index_text(
                    ocr_text, seg_asr_text, fig_types, seg.index,
                    formulas=segment_formulas(ocr_item.blocks) if ocr_item is not None else [],
                    figure_texts=figure_search_text(figs or []),
                )
            else:
                text = ""

            txt_vec = None
            if text:
                key = (text, ocr_text, seg_asr_text)
                cached = state.text_vecs.get(i)
                if cached is not None and cached[0] == key:
                    txt_vec = cached[1]
                else:
                    rec = await self.embedder.process(
                        text=text, dimension=embed_dim, ocr_text=ocr_text, asr_text=seg_asr_text
                    )
                    txt_vec = rec.embedding
                    state.text_vecs[i] = (key, txt_vec)
            vec = self._fuse(state.img_vecs[i], txt_vec)
            if vec is None:  # partial publish, no image vector and no text yet: matches nothing densely
                vec = np.zeros(embed_dim, dtype=np.float32)
            texts.append(text)
            vectors.append(list(np.asarray(vec, dtype=np.float32)))

            fields: Dict[str, Any] = {"asr_transcript": seg_asr_text, "asr_words_json": json.dumps(seg_words)}
            if ocr_item is not None:
                fields.update(
                    ocr_text=ocr_item.full_text,
                    ocr_json=json.dumps([b.model_dump() for b in ocr_item.blocks]),
                    has_figures=len(figs or []) > 0,
                    figures_json=json.dumps([f.model_dump() for f in (figs or [])]),
                )
            seg_fields.append(fields)

        index_mgr = SearchIndexManager(index_name=video_id, embedding_dim=embed_dim)
        # Old segments were deleted from SQLite; drop their vectors too (also replaces a
        # stale index built with another embedding dimension).
        index_mgr.reset()
        if state.seg_ids:
            index_mgr.add_segments(
                segment_ids=list(state.seg_ids), texts=texts, embeddings=np.array(vectors, dtype=np.float32)
            )
        else:
            index_mgr.save()

        modalities = []
        if any(v is not None for v in state.img_vecs):
            modalities.append("visual")
        if asr is not None:
            modalities.append("asr")
        ocr_slides = sum(1 for o in ocr_list if o is not None)
        if ocr_slides:
            modalities.append("ocr")
        return {"version": index_mgr.version, "modalities": modalities, "ocr_slides": ocr_slides, "segments": seg_fields}

    @staticmethod
    def _mark_ingestion_failed(db: Session, video_id: str, job: Optional[JobModel], error: str) -> None:
        """Mark the job and its video failed, so neither is left 'processing' forever."""
        try:
            now = datetime.now(timezone.utc)
            if job:
                job.status = "failed"
                job.error = error
                job.finished_at = now
            video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
            if video:
                video.status = "failed"
                video.updated_at = now
            db.commit()
        except Exception as mark_exc:
            db.rollback()
            logger.warning(f"[Ingestion Failed] Could not mark video '{video_id}' as failed: {mark_exc}")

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
        Raises LookupError if the video does not exist, ReindexInProgress if the same video
        is being reindexed already (two writers would overwrite each other's index version).
        """
        with _reindex_guard:
            if video_id in _reindexing:
                raise ReindexInProgress(video_id)
            _reindexing.add(video_id)
        try:
            return await self._reindex_video(db, video_id)
        finally:
            with _reindex_guard:
                _reindexing.discard(video_id)

    async def _reindex_video(self, db: Session, video_id: str) -> Dict[str, Any]:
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
            fig_dicts: List[Dict[str, Any]] = []
            try:
                fig_dicts = [f for f in json.loads(seg.figures_json or "[]") if isinstance(f, dict)]
                fig_types = [f.get("type", "") for f in fig_dicts]
            except Exception:
                pass
            text = build_segment_index_text(
                seg.ocr_text, seg.asr_transcript, fig_types, seg.segment_index,
                formulas=segment_formulas(seg.ocr_json), figure_texts=figure_search_text(fig_dicts),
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

    async def execute_search(
        self,
        db: Session,
        req: SearchRequest,
        allowed_video_ids: Optional[Set[str]] = None,
    ) -> SearchResponse:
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
            f"max_results={req.max_results} | min_conf={req.min_confidence} | vlm={req.enable_vlm_verification} | ai={req.ai_provider or 'default'}"
        )

        # Step 1: Parse natural language prompt
        query_schema = await self.intent_parser.process(raw_prompt=req.query)
        logger.info(
            f"[Intent Parsed] Topic: '{query_schema.topic}' | FigureType: {query_schema.figure_type} | "
            f"On-screen: '{query_schema.on_screen_text}' | Temporal: {query_schema.temporal}"
        )

        # Collect target videos. Videos still being indexed are searched with whatever
        # their index holds so far (progressive indexing) and flagged as partial.
        target_videos: List[VideoModel] = []
        if req.target.type == "video":
            video = db.query(VideoModel).filter(VideoModel.id == req.target.id).first()
            if video:
                target_videos.append(video)
        elif req.target.type == "videos":
            wanted = list(dict.fromkeys(req.target.ids or []))  # de-duplicate, keep order
            by_id = {v.id: v for v in db.query(VideoModel).filter(VideoModel.id.in_(wanted)).all()}
            target_videos.extend(by_id[v] for v in wanted if v in by_id)
        elif req.target.type == "corpus":
            corpus = db.query(CorpusModel).filter(CorpusModel.id == req.target.id).first()
            if corpus:
                target_videos.extend(corpus.videos)

        if allowed_video_ids is not None:
            target_videos = [v for v in target_videos if v.id in allowed_video_ids]

        video_ids = [v.id for v in target_videos if is_searchable(v)]
        partial_video_ids: Set[str] = {v.id for v in target_videos if is_partial(v)}
        modalities_by_video: Dict[str, List[str]] = {v.id: indexed_modalities(v) for v in target_videos}
        warnings = search_warnings(target_videos)
        for w in warnings:
            logger.info(f"[Search Warning] {w}")

        if not video_ids:
            logger.warning(f"[Search Aborted] No searchable target videos matching {req.target.describe()}.")
            return SearchResponse(
                query=req.query,
                parsed_schema=query_schema,
                results_count=0,
                hits=[],
                warnings=warnings,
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
        partial_segment_ids: Set[str] = set()
        all_cand_seg_ids = list({h.segment_id for h in all_lexical_hits + all_dense_hits})
        if all_cand_seg_ids:
            seg_rows = (
                db.query(
                    SegmentModel.id,
                    SegmentModel.ocr_text,
                    SegmentModel.asr_transcript,
                    SegmentModel.figures_json,
                    SegmentModel.ocr_json,
                    SegmentModel.video_id,
                )
                .filter(SegmentModel.id.in_(all_cand_seg_ids))
                .all()
            )
            for s_id, ocr_txt, asr_txt, f_json, o_json, seg_video_id in seg_rows:
                if seg_video_id in partial_video_ids:
                    partial_segment_ids.add(s_id)
                fig_types: List[str] = []
                fig_texts: List[str] = []
                if f_json:
                    try:
                        fig_dicts = [f for f in json.loads(f_json) if isinstance(f, dict)]
                        fig_types = [f.get("type", "").lower() for f in fig_dicts]
                        fig_texts = figure_search_text(fig_dicts)
                    except Exception:
                        pass
                formula_txt = formula_search_text(segment_formulas(o_json))
                segment_figures_map[s_id] = fig_types
                segment_ocr_map[s_id] = ocr_txt or ""
                segment_asr_map[s_id] = asr_txt or ""
                # Slide-side text besides OCR (formulas, chart text read by chart_processor):
                # a lexical hit on it is attributed to the slide (OCR), not to speech.
                segment_formula_map[s_id] = " ".join(t for t in (formula_txt, *fig_texts) if t)
                segment_texts_map[s_id] = " ".join(
                    [ocr_txt or "", formula_txt, *fig_texts, asr_txt or "", *fig_types]
                )

        ranker_kwargs: Dict[str, Any] = {}
        if partial_segment_ids and _accepts_kwarg(self.ranker.process, "partial_segment_ids"):
            ranker_kwargs["partial_segment_ids"] = partial_segment_ids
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
            **ranker_kwargs,
        )

        if not candidates:
            search_ms = (time.perf_counter() - t_search_start) * 1000
            logger.info(f"[Search Complete] 0 candidates met confidence threshold {req.min_confidence} ({search_ms:.2f}ms).")
            return SearchResponse(
                query=req.query,
                parsed_schema=query_schema,
                results_count=0,
                hits=[],
                warnings=warnings,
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
            hits = (await self._verify_candidates(db, req, batch, partial_video_ids, modalities_by_video, warnings))[:req.max_results]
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
            warnings=warnings,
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

    async def _verify_candidates(
        self,
        db: Session,
        req: SearchRequest,
        candidates,
        partial_video_ids: Optional[Set[str]] = None,
        modalities_by_video: Optional[Dict[str, List[str]]] = None,
        warnings: Optional[List[str]] = None,
    ) -> List[SearchHit]:
        """Verify one round of candidates and build the hits that pass verification and the cutoff."""
        partial_video_ids = partial_video_ids or set()
        modalities_by_video = modalities_by_video or {}
        cand_segs = []
        for cand in candidates:
            seg = db.query(SegmentModel).filter(SegmentModel.id == cand.segment_id).first()
            if seg:
                cand_segs.append((cand, seg))

        # A slide of a video still being indexed may have no OCR/ASR text yet. A text-only
        # verifier would reject it for "no overlap", so it is returned unverified instead.
        verifier = select_verifier(self.verifier, req.ai_provider)
        sees_images = bool(getattr(verifier, "sees_images", False))
        unverifiable = [
            seg.video_id in partial_video_ids and not (seg.ocr_text or seg.asr_transcript) and not sees_images
            for _, seg in cand_segs
        ]

        vlm_results: List[Optional[VLMVerificationRecord]] = [None] * len(cand_segs)
        to_verify = [i for i, skip in enumerate(unverifiable) if not skip]
        if req.enable_vlm_verification and verifier is not None and to_verify:
            items = [
                VerificationItem(
                    keyframe_image=str(resolve_stored_path(cand_segs[i][1].keyframe_path, KEYFRAMES_DIR) or ""),
                    ocr_context=cand_segs[i][1].ocr_text or "",
                    asr_context=cand_segs[i][1].asr_transcript or "",
                )
                for i in to_verify
            ]
            if isinstance(verifier, (ClaudeVerifier, HuggingFaceRerankVerifier)):
                results, warning = await verifier.verify_with_warning(items, req.query)
                if warning and warnings is not None and warning not in warnings:
                    warnings.append(warning)
            elif isinstance(verifier, BaseVLMVerifier):
                # One call for all candidates (a single API request for API-backed verifiers).
                results = list(await verifier.process_batch(items, req.query))
            else:
                results = [
                    await verifier.process(
                        keyframe_image=it.keyframe_image,
                        raw_prompt=req.query,
                        ocr_context=it.ocr_context,
                        asr_context=it.asr_context,
                    )
                    for it in items
                ]
            for i, res in zip(to_verify, results):
                vlm_results[i] = res

        hits: List[SearchHit] = []
        for (cand, seg), vlm_res, skipped in zip(cand_segs, vlm_results, unverifiable):
            reason = f"Matched via {', '.join(m.value.upper() for m in cand.matched_modalities)} search."
            if skipped and req.enable_vlm_verification:
                reason += " Unverified: this slide's text is not indexed yet."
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
                    partial_index=seg.video_id in partial_video_ids,
                    indexed_modalities=modalities_by_video.get(seg.video_id, []),
                )
            )
        return hits


# Global default instance of the orchestrator
default_orchestrator = PipelineOrchestrator()
