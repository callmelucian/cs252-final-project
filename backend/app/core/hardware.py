"""
Hardware effort levels: how much of the machine one ingestion job may use.

The user picks a level per upload / reprocess (``effort``); each level is a fixed
share of the machine's CPU threads, split between the stages that run at the same
time. Speech recognition runs alongside the other stages for the whole job, so it
gets its own slice (ASR_SHARE of the budget) and the remaining threads go to
whichever of segmentation, image/text embedding or OCR is running (those run one
after another). The peak stays close to the level's thread budget.

Thread counts are applied to:
  - OCR (PaddleOCR ``cpu_threads``) and ASR (faster-whisper ``cpu_threads``): set when
    the model is created, so changing the level reloads that model once;
  - PyTorch (SigLIP2 embedder) and OpenCV (segmentation): process-wide settings,
    applied when a job starts (with overlapping jobs, the latest job's level wins);
  - ffmpeg keyframe extraction (``-threads``).
GPU work is not limited by these levels (GPU use is chosen with OCR_DEVICE / ASR_DEVICE).
"""
from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass
from enum import Enum
from typing import Dict, List

logger = logging.getLogger("app.core.hardware")


class EffortLevel(str, Enum):
    LOW = "low"
    BALANCED = "balanced"
    HIGH = "high"
    MAX = "max"


@dataclass(frozen=True)
class EffortSpec:
    label: str
    description: str
    cpu_share: float  # share of the machine's CPU threads one job may use


# Predefined levels (the technical thresholds). Keep cpu_share increasing.
EFFORT_LEVELS: Dict[EffortLevel, EffortSpec] = {
    EffortLevel.LOW: EffortSpec(
        "Low", "Uses about a quarter of the CPU; the computer stays responsive, indexing is slowest.", 0.25
    ),
    EffortLevel.BALANCED: EffortSpec(
        "Balanced", "Uses about half of the CPU; a good default on a shared laptop.", 0.50
    ),
    EffortLevel.HIGH: EffortSpec(
        "High", "Uses about three quarters of the CPU; faster, other apps may slow down.", 0.75
    ),
    EffortLevel.MAX: EffortSpec(
        "Max", "Uses every CPU thread; fastest, the machine is busy until indexing ends.", 1.00
    ),
}

ASR_SHARE = 0.4  # slice of the budget for speech recognition (runs alongside everything)
DEFAULT_EFFORT = EffortLevel.BALANCED


@dataclass(frozen=True)
class ThreadBudget:
    level: EffortLevel
    cpu_count: int
    total: int  # threads the job may use at its peak
    asr: int  # faster-whisper
    ocr: int  # PaddleOCR / PP-StructureV3
    embed: int  # PyTorch (SigLIP2)
    video: int  # OpenCV / ffmpeg (segmentation, keyframes)

    def as_dict(self) -> Dict[str, int]:
        return {"total": self.total, "asr": self.asr, "ocr": self.ocr, "embed": self.embed, "video": self.video}

    def describe(self) -> str:
        return (
            f"{self.level.value}: {self.total}/{self.cpu_count} CPU threads "
            f"(OCR {self.ocr}, ASR {self.asr}, embedding {self.embed}, video {self.video})"
        )


def cpu_count() -> int:
    """CPU threads available to this process (HARDWARE_CPU_COUNT overrides, e.g. in containers)."""
    override = os.getenv("HARDWARE_CPU_COUNT")
    if override:
        try:
            return max(1, int(override))
        except ValueError:
            logger.warning(f"Ignoring invalid HARDWARE_CPU_COUNT={override!r}.")
    try:
        return max(1, len(os.sched_getaffinity(0)))  # respects CPU pinning / cgroups cpusets
    except (AttributeError, OSError):
        return max(1, os.cpu_count() or 1)


def default_effort() -> EffortLevel:
    raw = (os.getenv("HARDWARE_EFFORT") or DEFAULT_EFFORT.value).strip().lower()
    try:
        return EffortLevel(raw)
    except ValueError:
        logger.warning(f"Unknown HARDWARE_EFFORT={raw!r}; using '{DEFAULT_EFFORT.value}'.")
        return DEFAULT_EFFORT


def parse_effort(value) -> EffortLevel:
    """Effort level from a stored/requested value; unknown or empty -> the server default."""
    if isinstance(value, EffortLevel):
        return value
    try:
        return EffortLevel(str(value or "").strip().lower())
    except ValueError:
        return default_effort()


def thread_budget(level, cores: int = 0) -> ThreadBudget:
    level = parse_effort(level)
    cores = cores or cpu_count()
    total = max(1, round(cores * EFFORT_LEVELS[level].cpu_share))
    asr = max(1, round(total * ASR_SHARE))
    work = max(1, total - asr)  # segmentation, embedding and OCR run one after another
    return ThreadBudget(level=level, cpu_count=cores, total=total, asr=asr, ocr=work, embed=work, video=work)


def all_budgets(cores: int = 0) -> List[ThreadBudget]:
    return [thread_budget(level, cores) for level in EFFORT_LEVELS]


def apply_process_wide(budget: ThreadBudget) -> None:
    """Apply the thread limits that are process-wide settings (PyTorch, OpenCV)."""
    torch = sys.modules.get("torch")  # only if already in use: never import torch just for this
    if torch is not None:
        try:
            torch.set_num_threads(budget.embed)
        except Exception as exc:  # pragma: no cover - depends on the torch build
            logger.debug(f"[Hardware] torch.set_num_threads failed: {exc}")
    try:
        import cv2

        cv2.setNumThreads(budget.video)
    except Exception as exc:  # pragma: no cover - OpenCV missing
        logger.debug(f"[Hardware] cv2.setNumThreads failed: {exc}")
