"""Standalone CPU-native CV + OCR chart analyzer with zero VLM dependencies."""

from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
from PIL import Image

from chart_processor.core.image_ops import to_bgr_array, to_rgb_image
from chart_processor.schemas.detection import FigureType

from .cv_geometry import detect_plot_structure, extract_foreground_colors, group_chart_tokens
from .ocr_backends import (
    OCRToken,
    create_ocr_engine,
    extract_left_margin_rotated_tokens,
)
from .subtype_classifier import TinyCLIPSubtypeClassifier

logger = logging.getLogger(__name__)


@dataclass
class NativeExtractionResult:
    """Standalone structured output returned by NativeChartAnalyzer."""

    figure_id: str
    figure_type: FigureType
    subtype_confidence: float
    title: Optional[str] = None
    x_axis_label: Optional[str] = None
    x_ticks: List[str] = field(default_factory=list)
    x_categories: List[str] = field(default_factory=list)
    x_range: Optional[List[float]] = None
    y_axis_label: Optional[str] = None
    y_ticks: List[str] = field(default_factory=list)
    y_range: Optional[List[float]] = None
    series_names: List[str] = field(default_factory=list)
    colors: List[str] = field(default_factory=list)
    shapes: List[str] = field(default_factory=list)
    inside_tokens: List[str] = field(default_factory=list)
    all_tokens: List[OCRToken] = field(default_factory=list)
    plot_box: Optional[Tuple[int, int, int, int]] = None
    is_likely_chart: bool = True
    fp_reason: Optional[str] = None
    semantic_summary: str = ""
    engine: str = "rapidocr"
    timings_ms: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a JSON-friendly dictionary."""
        data = asdict(self)
        data["figure_type"] = self.figure_type.value
        return data


def _build_semantic_summary(
    figure_type: FigureType,
    title: Optional[str],
    x_label: Optional[str],
    y_label: Optional[str],
    x_range: Optional[List[float]],
    y_range: Optional[List[float]],
    series_names: List[str],
    colors: List[str],
) -> str:
    parts = [f"{figure_type.value.replace('_', ' ')}"]
    if title:
        parts.append(f"titled '{title}'")
    axis_bits: List[str] = []
    if y_label or y_range:
        desc = y_label or "y"
        if y_range:
            desc += f" [{y_range[0]:g}..{y_range[1]:g}]"
        axis_bits.append(desc)
    if x_label or x_range:
        desc = x_label or "x"
        if x_range:
            desc += f" [{x_range[0]:g}..{x_range[1]:g}]"
        axis_bits.append(desc)
    if axis_bits:
        parts.append("plotting " + " vs ".join(axis_bits))
    if series_names:
        parts.append("series/labels: " + ", ".join(series_names[:5]))
    if colors:
        parts.append("colors: " + ", ".join(colors[:3]))
    return "; ".join(parts) + "."


def _assess_chart_likelihood(
    figure_type: FigureType,
    subtype_prob: float,
    cv_cues: Dict[str, Any],
    grouped: Dict[str, Any],
) -> Tuple[bool, Optional[str]]:
    """Lightweight structural consistency check useful for downstream FP rejection."""
    tick_count = len(grouped.get("x_ticks", [])) + len(grouped.get("y_ticks", []))
    has_plot = cv_cues.get("plot_box") is not None
    has_bars = bool(cv_cues.get("has_bars", False))
    non_chart_pred = figure_type in (FigureType.EQUATION, FigureType.DIAGRAM, FigureType.OTHER)

    if non_chart_pred and subtype_prob >= 0.55 and not has_plot and not has_bars and tick_count < 3:
        return False, f"no_axes_or_ticks_and_{figure_type.value}({subtype_prob:.2f})"
    if not has_plot and not has_bars and tick_count == 0 and figure_type == FigureType.EQUATION:
        return False, "equation_without_plot_geometry"
    return True, None


class NativeChartAnalyzer:
    """Standalone CV + TinyCLIP + CPU-OCR analyzer with zero VLM dependencies."""

    def __init__(
        self,
        ocr_engine: str = "rapidocr",
        device: str = "cpu",
        use_rotated_y_ocr: bool = True,
        use_clip_subtype: bool = True,
        offline_mode: bool = False,
        clip_model: Optional[Any] = None,
        clip_processor: Optional[Any] = None,
    ) -> None:
        self.ocr_engine_name = ocr_engine.lower()
        self.device = device
        self.use_rotated_y_ocr = use_rotated_y_ocr
        self.use_clip_subtype = use_clip_subtype
        self.offline_mode = offline_mode

        self._ocr = create_ocr_engine(self.ocr_engine_name, offline_mode=offline_mode)
        self._classifier = (
            TinyCLIPSubtypeClassifier(
                device=device,
                offline_mode=offline_mode,
                clip_model=clip_model,
                clip_processor=clip_processor,
            )
            if use_clip_subtype
            else None
        )

    def analyze(
        self,
        image_input: Union[str, np.ndarray, Image.Image],
        figure_id: str = "fig_01",
    ) -> NativeExtractionResult:
        """Analyze a chart image or crop using CV geometry, TinyCLIP, and CPU OCR."""
        bgr = to_bgr_array(image_input)
        pil_rgb = to_rgb_image(bgr)
        h, w = bgr.shape[:2]

        t0 = time.perf_counter()
        colors = extract_foreground_colors(bgr)
        cv_cues = detect_plot_structure(bgr)
        cv_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        if self._classifier is not None:
            fig_type, sub_prob, _ = self._classifier.classify(pil_rgb, cv_cues=cv_cues)
        else:
            fig_type = FigureType.BAR_CHART if cv_cues["has_bars"] else FigureType.LINE_PLOT
            sub_prob = 0.65
        clip_ms = (time.perf_counter() - t1) * 1000.0

        t2 = time.perf_counter()
        tokens = self._ocr.predict_bgr(bgr)
        ocr_ms = (time.perf_counter() - t2) * 1000.0

        grouped = group_chart_tokens(tokens, w=w, h=h, plot_box=cv_cues["plot_box"])

        rot_ms = 0.0
        if (
            self.use_rotated_y_ocr
            and not self.offline_mode
            and grouped["y_axis_label"] is None
            and cv_cues["plot_box"] is not None
            and fig_type in (FigureType.LINE_PLOT, FigureType.SCATTER_PLOT)
            and len(grouped["y_ticks"]) >= 2
        ):
            t3 = time.perf_counter()
            rot_tokens = extract_left_margin_rotated_tokens(
                self._ocr, bgr, plot_box=cv_cues["plot_box"]
            )
            rot_ms = (time.perf_counter() - t3) * 1000.0
            if rot_tokens:
                tokens = list(tokens) + rot_tokens
                grouped = group_chart_tokens(tokens, w=w, h=h, plot_box=cv_cues["plot_box"])

        is_chart, fp_reason = _assess_chart_likelihood(fig_type, sub_prob, cv_cues, grouped)
        summary = _build_semantic_summary(
            figure_type=fig_type,
            title=grouped["title"],
            x_label=grouped["x_axis_label"],
            y_label=grouped["y_axis_label"],
            x_range=grouped["x_range"],
            y_range=grouped["y_range"],
            series_names=grouped["series_names"],
            colors=colors,
        )

        return NativeExtractionResult(
            figure_id=figure_id,
            figure_type=fig_type,
            subtype_confidence=round(sub_prob, 4),
            title=grouped["title"],
            x_axis_label=grouped["x_axis_label"],
            x_ticks=grouped["x_ticks"],
            x_categories=grouped["x_categories"],
            x_range=grouped["x_range"],
            y_axis_label=grouped["y_axis_label"],
            y_ticks=grouped["y_ticks"],
            y_range=grouped["y_range"],
            series_names=grouped["series_names"],
            colors=colors,
            shapes=cv_cues["shapes"],
            inside_tokens=grouped["inside_tokens"],
            all_tokens=list(tokens),
            plot_box=cv_cues["plot_box"],
            is_likely_chart=is_chart,
            fp_reason=fp_reason,
            semantic_summary=summary,
            engine=self.ocr_engine_name,
            timings_ms={
                "cv_ms": round(cv_ms, 2),
                "clip_ms": round(clip_ms, 2),
                "ocr_ms": round(ocr_ms, 2),
                "rotated_y_ms": round(rot_ms, 2),
                "total_ms": round(cv_ms + clip_ms + ocr_ms + rot_ms, 2),
            },
        )


def extract_native_chart(
    image_input: Union[str, np.ndarray, Image.Image],
    figure_id: str = "fig_01",
    ocr_engine: str = "rapidocr",
    device: str = "cpu",
    offline_mode: bool = False,
) -> NativeExtractionResult:
    """Convenience standalone entry point for native CV+OCR extraction."""
    analyzer = NativeChartAnalyzer(
        ocr_engine=ocr_engine,
        device=device,
        offline_mode=offline_mode,
    )
    return analyzer.analyze(image_input, figure_id=figure_id)
