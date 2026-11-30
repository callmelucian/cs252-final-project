"""
Live per-stage progress for progressive ingestion.

Stages run partly in parallel (ASR runs alongside segmentation, visual indexing and
OCR), and their work happens in worker threads. Worker threads only report progress
in memory (``update``); the ingestion coroutine calls ``flush`` regularly, which writes
the ``job_stages`` rows and the job's summary fields (status, progress_percent,
detail_message) in one short transaction, at most once per ``min_interval_s`` unless
forced (stage transitions are always forced).
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.db_models import JobModel, JobStageModel

logger = logging.getLogger("app.pipeline.progress")

SEGMENTING = "segmenting"
VISUAL_INDEXING = "visual_indexing"
TRANSCRIBING = "transcribing"
OCR = "ocr"
FINALIZING = "finalizing"

# Display order and weight of each stage in the overall progress_percent.
STAGE_WEIGHTS: Dict[str, float] = {
    SEGMENTING: 15.0,
    VISUAL_INDEXING: 5.0,
    TRANSCRIBING: 30.0,
    OCR: 45.0,
    FINALIZING: 5.0,
}
STAGE_ORDER: List[str] = list(STAGE_WEIGHTS)

# Which running stage the legacy single job.status field reports (first match wins).
_STATUS_PRIORITY = [SEGMENTING, VISUAL_INDEXING, OCR, TRANSCRIBING, FINALIZING]

_STAGE_LABELS = {
    SEGMENTING: "Detecting slide changes and extracting keyframes",
    VISUAL_INDEXING: "Indexing slide images",
    TRANSCRIBING: "Transcribing speech",
    OCR: "Reading slide text, formulas and figures",
    FINALIZING: "Building the final index",
}

PENDING, RUNNING, DONE, FAILED, SKIPPED = "pending", "running", "done", "failed", "skipped"
FINISHED_STATES = {DONE, FAILED, SKIPPED}


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class _Stage:
    name: str
    position: int
    status: str = PENDING
    done: float = 0.0
    total: Optional[float] = None
    unit: Optional[str] = None
    message: Optional[str] = None
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    def fraction(self) -> float:
        if self.status in FINISHED_STATES:
            return 1.0
        if self.status != RUNNING or not self.total:
            return 0.0
        return max(0.0, min(1.0, self.done / self.total))


@dataclass
class StageTracker:
    db_factory: Callable[[], Session]
    job_id: str
    min_interval_s: float = 1.0
    _stages: Dict[str, _Stage] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _dirty: bool = True
    _last_flush: float = 0.0

    def __post_init__(self) -> None:
        for pos, name in enumerate(STAGE_ORDER):
            self._stages[name] = _Stage(name=name, position=pos)

    # ---- reporting (any thread) ---------------------------------------------------

    def start(self, stage: str, total: Optional[float] = None, unit: Optional[str] = None,
              message: Optional[str] = None) -> None:
        with self._lock:
            st = self._stages[stage]
            st.status, st.done, st.total, st.unit = RUNNING, 0.0, total, unit
            st.message = message or _STAGE_LABELS.get(stage)
            st.started_at = _now()
            self._dirty = True

    def update(self, stage: str, done: float, total: Optional[float] = None,
               message: Optional[str] = None, unit: Optional[str] = None) -> None:
        with self._lock:
            st = self._stages[stage]
            if st.status != RUNNING:
                return
            if unit is not None:
                st.unit = unit
            if total is not None:
                st.total = total
            # Progress only moves forward.
            st.done = max(st.done, float(done))
            if st.total:
                st.done = min(st.done, float(st.total))
            if message:
                st.message = message
            self._dirty = True

    def finish(self, stage: str, status: str = DONE, message: Optional[str] = None,
               error: Optional[str] = None) -> None:
        with self._lock:
            st = self._stages[stage]
            st.status = status
            if status == DONE and st.total:
                st.done = st.total
            if message:
                st.message = message
            st.error = error
            if st.started_at is None:
                st.started_at = _now()
            st.finished_at = _now()
            self._dirty = True

    def status_of(self, stage: str) -> str:
        with self._lock:
            return self._stages[stage].status

    def fail_running(self, error: str) -> None:
        """Mark every still-running stage failed (the whole job is failing)."""
        with self._lock:
            running = [n for n, st in self._stages.items() if st.status == RUNNING]
        for name in running:
            self.finish(name, status=FAILED, error=error)

    def failed_stages(self) -> List[_Stage]:
        with self._lock:
            return [st for st in self._stages.values() if st.status == FAILED]

    def progress_percent(self) -> int:
        with self._lock:
            return self._progress_locked()

    def _progress_locked(self) -> int:
        total_w = sum(STAGE_WEIGHTS.values())
        got = sum(STAGE_WEIGHTS[n] * st.fraction() for n, st in self._stages.items())
        return int(min(100.0, round(100.0 * got / total_w)))

    # ---- persistence (ingestion coroutine) ---------------------------------------

    def flush(self, force: bool = False, job_status: Optional[str] = None) -> None:
        """Write stage rows + job summary when something changed (throttled unless forced)."""
        now = time.monotonic()
        with self._lock:
            if not force and (not self._dirty or now - self._last_flush < self.min_interval_s):
                return
            snapshot = [_Stage(**vars(st)) for st in self._stages.values()]
            progress = self._progress_locked()
            self._dirty = False
            self._last_flush = now

        running = [st for st in snapshot if st.status == RUNNING]
        if job_status is None:
            by_name = {st.name: st for st in running}
            job_status = next((n for n in _STATUS_PRIORITY if n in by_name), None)
        detail = "; ".join(self._describe(st) for st in running) or None

        db = self.db_factory()
        try:
            job = db.query(JobModel).filter(JobModel.id == self.job_id).first()
            if job is None:
                return  # deleted with its video; the pipeline notices and cancels
            rows = {r.stage: r for r in db.query(JobStageModel).filter(JobStageModel.job_id == self.job_id)}
            for st in snapshot:
                row = rows.get(st.name) or JobStageModel(job_id=self.job_id, stage=st.name)
                row.position, row.status = st.position, st.status
                row.done, row.total, row.unit = st.done, st.total, st.unit
                row.message, row.error = st.message, st.error
                row.started_at, row.finished_at = st.started_at, st.finished_at
                if st.name not in rows:
                    db.add(row)
            if job_status:
                job.status = job_status
            # Never move the overall bar backwards (e.g. a stage restarting).
            job.progress_percent = max(job.progress_percent or 0, progress) if job_status != "completed" else 100
            if detail:
                job.detail_message = detail
            db.commit()
        except Exception as exc:  # progress must never break ingestion
            db.rollback()
            logger.debug(f"[Progress] Could not write progress of job '{self.job_id}': {exc}")
            with self._lock:
                self._dirty = True
        finally:
            db.close()

    @staticmethod
    def _describe(st: _Stage) -> str:
        label = st.message or _STAGE_LABELS.get(st.name, st.name)
        if st.total:
            if st.unit == "s":
                return f"{label} ({int(st.done) // 60}:{int(st.done) % 60:02d} / {int(st.total) // 60}:{int(st.total) % 60:02d})"
            return f"{label} ({int(st.done)}/{int(st.total)} {st.unit or ''})".replace(" )", ")")
        return label
