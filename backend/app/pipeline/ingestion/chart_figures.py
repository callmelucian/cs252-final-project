"""
Figure stage backed by the team's `chart_processor` package (Module 4 extension).

`ChartProcessorFigureDetector` wraps the regular figure detector (PP-StructureV3 layout, or
the mock) and adds what chart_processor finds on each slide keyframe:

1. Layout detection with the DocLayNet YOLOv8n weights shipped in `chart_processor/models/`
   (pictures, tables, ...). Each region becomes a `FigureRecord`.
2. Optionally (`CHART_EXTRACTOR_MODEL` = qwen2-vl | smol-vlm | deplot), a vision-language
   model reads each region: title, axes, series, colours and a summary. That text is stored
   on the figure (`title`, `description`) and indexed with the slide, so "bar chart of
   renewable energy growth" can match a chart whose words are not in the slide's OCR.

Guarantees:
- Opt-in: only used when `USE_CHART_PROCESSOR=1` (see orchestrator.get_default_figures_stage).
- Never indexes invented text: chart_processor's extractors return canned demo answers when
  their model weights are not available. The adapter checks that the model really loaded and
  otherwise keeps detection only (no title/description).
- Never fails ingestion: any chart_processor error is logged once and the wrapped detector's
  figures are returned unchanged.
"""
from __future__ import annotations

import inspect
import logging
import os
import sys
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np

from app.pipeline.ingestion.figures import BaseFigureDetector
from app.schemas.pipeline import FigureRecord, FigureType

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parents[4]
_DEFAULT_SRC = _REPO_ROOT / "chart_processor" / "src"
_DEFAULT_WEIGHTS = _REPO_ROOT / "chart_processor" / "models" / "yolov8n_doclaynet.pt"

# chart_processor figure types -> backend FigureType (the subtype is kept on the record).
_TYPE_MAP = {
    "bar_chart": FigureType.CHART,
    "line_plot": FigureType.CHART,
    "pie_chart": FigureType.CHART,
    "scatter_plot": FigureType.CHART,
    "flowchart": FigureType.DIAGRAM,
    "neural_network": FigureType.DIAGRAM,
    "diagram": FigureType.DIAGRAM,
    "table": FigureType.TABLE,
    "equation": FigureType.EQUATION,
    "other": FigureType.OTHER,
}

# DocLayNet / generic layout labels treated as figures.
_FIGURE_LABELS = ["picture", "figure", "chart", "diagram", "table"]

EXTRACTORS = ("none", "qwen2-vl", "smol-vlm", "deplot")


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


def _iou(a: List[float], b: List[float]) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def merge_figures(base: List[FigureRecord], extra: List[FigureRecord], iou_threshold: float = 0.5) -> List[FigureRecord]:
    """Base figures plus chart_processor figures. An overlapping pair is merged into one record:
    chart_processor's subtype/title/description win; the base keeps its colours and table data."""
    merged = [f.model_copy(deep=True) for f in base]
    for fig in extra:
        match = next((m for m in merged if _iou(m.bbox, fig.bbox) >= iou_threshold), None)
        if match is None:
            merged.append(fig)
            continue
        if fig.subtype:
            match.subtype = fig.subtype
            if fig.type != FigureType.OTHER:
                match.type = fig.type
        match.title = fig.title or match.title
        match.description = fig.description or match.description
        match.confidence = max(match.confidence, fig.confidence)
    return merged


def figure_search_text(figures: List[Any]) -> List[str]:
    """Indexable text of a segment's figures (titles/descriptions), from records or their JSON dicts."""
    texts: List[str] = []
    for f in figures or []:
        get = f.get if isinstance(f, dict) else (lambda k, _f=f: getattr(_f, k, None))
        desc = get("description") or ""
        title = get("title") or ""
        if desc:
            texts.append(desc if not title or title in desc else f"{title}. {desc}")
        elif title:
            texts.append(title)
    return texts


class ChartProcessorFigureDetector(BaseFigureDetector):
    """Wraps a figure detector and adds chart_processor layout detection (+ optional VLM reading)."""

    def __init__(
        self,
        base: BaseFigureDetector,
        extractor_model: Optional[str] = None,
        layout_weights: Optional[Union[str, Path]] = None,
        device: Optional[str] = None,
        min_confidence: Optional[float] = None,
    ) -> None:
        self.base = base
        name = (extractor_model or os.getenv("CHART_EXTRACTOR_MODEL", "none")).strip().lower()
        if name not in EXTRACTORS:
            logger.warning(f"[Chart Processor] Unknown CHART_EXTRACTOR_MODEL '{name}'; using detection only.")
            name = "none"
        self.extractor_model = name
        self.layout_weights = Path(layout_weights or os.getenv("CHART_LAYOUT_WEIGHTS") or _DEFAULT_WEIGHTS)
        self.device = (device or os.getenv("CHART_DEVICE", "cpu")).strip().lower()
        self.min_confidence = min_confidence if min_confidence is not None else _env_float("CHART_MIN_CONFIDENCE", 0.20)
        self._lock = threading.Lock()
        self._loaded = False
        self._disabled_reason: Optional[str] = None
        self._detector: Any = None
        self._extractor: Any = None
        self._crop_manager: Any = None
        self._vlm_ready = False

    # ---- status ---------------------------------------------------------------------
    def describe(self) -> str:
        """Human-readable status for GET /system/info."""
        if self._disabled_reason:
            return f"unavailable ({self._disabled_reason}); using the base detector only"
        layout = f"layout {self.layout_weights.name}"
        if self.extractor_model == "none":
            return f"{layout}, detection only (CHART_EXTRACTOR_MODEL=none)"
        if not self._loaded:
            return f"{layout}, extractor {self.extractor_model} (loads on first slide)"
        if self._vlm_ready:
            return f"{layout}, extractor {self.extractor_model}"
        return f"{layout}, extractor {self.extractor_model} weights not found: detection only"

    @property
    def vlm_ready(self) -> bool:
        return self._vlm_ready

    # ---- loading --------------------------------------------------------------------
    def _import_path(self) -> None:
        src = Path(os.getenv("CHART_PROCESSOR_SRC") or _DEFAULT_SRC)
        if src.is_dir() and str(src) not in sys.path:
            sys.path.insert(0, str(src))

    def _load(self) -> None:
        if self._loaded or self._disabled_reason:
            return
        with self._lock:
            if self._loaded or self._disabled_reason:
                return
            try:
                self._import_path()
                from chart_processor.modules.detector.yolo_layout import YOLOLayoutDetector
                from chart_processor.modules.extractor.crop_manager import CropManager
            except Exception as exc:  # package or its dependencies (ultralytics, ...) missing
                self._disabled_reason = f"chart_processor not importable: {exc}"
                logger.warning(f"[Chart Processor] Disabled: {self._disabled_reason}")
                return

            if not self.layout_weights.is_file():
                self._disabled_reason = f"layout weights not found at {self.layout_weights}"
                logger.warning(f"[Chart Processor] Disabled: {self._disabled_reason}")
                return

            detector = YOLOLayoutDetector(
                model_name=str(self.layout_weights),
                device=self.device,
                conf_threshold=self.min_confidence,
                target_classes=_FIGURE_LABELS,
            )
            detector._load_model()
            if detector._model is None:
                self._disabled_reason = f"could not load {self.layout_weights.name} (is ultralytics installed?)"
                logger.warning(f"[Chart Processor] Disabled: {self._disabled_reason}")
                return
            # With real layout weights, trust the model: chart_processor's colour-blob heuristic
            # (used when the model finds no figure) marks coloured text and logos as charts.
            detector._heuristic_chart_detection = lambda *a, **k: []
            self._detector = detector
            self._crop_manager = CropManager(save_crops=False)

            if self.extractor_model != "none":
                self._extractor = self._make_extractor()
            self._loaded = True
            logger.info(f"[Chart Processor] Ready: {self.describe()}.")

    def _make_extractor(self) -> Any:
        try:
            from chart_processor.modules.extractor.engines import DePlotExtractor, QwenVLExtractor, SmolVLMExtractor

            if self.extractor_model == "smol-vlm":
                extractor = SmolVLMExtractor(device=self.device)
            elif self.extractor_model == "deplot":
                extractor = DePlotExtractor(device=self.device)
            else:
                extractor = QwenVLExtractor(device=self.device)
            extractor._load_engine()
        except Exception as exc:
            logger.warning(f"[Chart Processor] Extractor '{self.extractor_model}' unavailable: {exc}")
            return None
        # chart_processor extractors fall back to canned demo answers without weights; never index those.
        self._vlm_ready = getattr(extractor, "_model", None) is not None and getattr(extractor, "_processor", None) is not None
        if not self._vlm_ready:
            logger.warning(
                f"[Chart Processor] {self.extractor_model} weights are not available locally; "
                "charts are detected but not read (their placeholder text is not indexed)."
            )
            return None
        return extractor

    # ---- detection ------------------------------------------------------------------
    def detect(self, keyframe_image: Union[str, Path, np.ndarray], slide_index: int = 1) -> List[FigureRecord]:
        """chart_processor figures of one keyframe (empty when it is unavailable)."""
        self._load()
        if not self._loaded:
            return []
        import cv2

        frame = cv2.imread(str(keyframe_image)) if isinstance(keyframe_image, (str, Path)) else keyframe_image
        if frame is None:
            return []
        layout = self._detector.detect_layout(frame, slide_id=f"slide_{slide_index:03d}")
        figures: List[FigureRecord] = []
        for idx, det in enumerate(layout.detections, start=1):
            subtype = det.figure_type.value if hasattr(det.figure_type, "value") else str(det.figure_type)
            title = description = None
            if self._extractor is not None:
                try:
                    from chart_processor.modules.schema_bridge.validator import build_segment_figure_record

                    crop = self._crop_manager.extract_crop(frame, det.bbox.as_tuple(), figure_id=f"fig_{idx:02d}")
                    chart = self._extractor.extract_chart_data(crop, figure_id=f"slide_{slide_index:03d}_fig_{idx:02d}")
                    record = build_segment_figure_record(f"fig_{idx:02d}", det, chart)
                    subtype = record.figure_type.value if hasattr(record.figure_type, "value") else str(record.figure_type)
                    title = record.title
                    description = record.searchable_text or None
                except Exception as exc:
                    logger.warning(f"[Chart Processor] Could not read figure {idx} of slide {slide_index}: {exc}")
            figures.append(
                FigureRecord(
                    type=_TYPE_MAP.get(subtype, FigureType.DIAGRAM),
                    subtype=subtype,
                    bbox=[det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2],
                    confidence=max(0.0, min(1.0, float(det.confidence))),
                    title=title,
                    description=description,
                )
            )
        return figures

    async def process(
        self,
        keyframe_image: Union[str, Path, np.ndarray],
        slide_index: int = 1,
        cpu_threads: Optional[int] = None,
    ) -> List[FigureRecord]:
        kwargs: Dict[str, Any] = {}
        if cpu_threads is not None and "cpu_threads" in inspect.signature(self.base.process).parameters:
            kwargs["cpu_threads"] = cpu_threads
        base_figures = await self.base.process(keyframe_image=keyframe_image, slide_index=slide_index, **kwargs)
        try:
            extra = self.detect(keyframe_image, slide_index=slide_index)
        except Exception as exc:
            logger.warning(f"[Chart Processor] Slide {slide_index}: detection failed ({exc}); using base figures.")
            return base_figures
        return merge_figures(base_figures, extra) if extra else base_figures
