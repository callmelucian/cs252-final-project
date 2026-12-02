"""Thin Option 1 BaseExtractor adapter wrapping the standalone native_extractor module."""

from __future__ import annotations

from typing import Any, List, Optional
from PIL import Image

from ..base import BaseExtractor
from chart_processor.modules.native_extractor import (
    NativeChartAnalyzer,
    NativeExtractionResult,
)
from chart_processor.schemas.chart_data import (
    AxesConfig,
    AxisData,
    ChartData,
    DataSeries,
    VisualCues,
)


class NativeOCRExtractor(BaseExtractor):
    """CPU-native ChartData extractor backed by standalone NativeChartAnalyzer."""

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
        self.ocr_engine = ocr_engine
        self.device = device
        self.analyzer = NativeChartAnalyzer(
            ocr_engine=ocr_engine,
            device=device,
            use_rotated_y_ocr=use_rotated_y_ocr,
            use_clip_subtype=use_clip_subtype,
            offline_mode=offline_mode,
            clip_model=clip_model,
            clip_processor=clip_processor,
        )
        self.last_result: Optional[NativeExtractionResult] = None

    def share_clip_components(self, clip_model: Any, clip_processor: Any) -> None:
        """Optionally reuse preloaded TinyCLIP weights without duplicating RAM on CPU."""
        clf = self.analyzer._classifier
        if clf is not None and clf._model is None and clip_model is not None:
            clf._model = clip_model
            clf._proc = clip_processor

    def extract_chart_data(
        self,
        crop_image: Image.Image,
        figure_id: str = "fig_01",
    ) -> ChartData:
        """Analyze cropped chart via NativeChartAnalyzer and map to canonical ChartData."""
        res = self.analyzer.analyze(crop_image, figure_id=figure_id)
        self.last_result = res

        x_cats = res.x_categories if res.x_categories else res.x_ticks
        x_axis = (
            AxisData(label=res.x_axis_label, categories=x_cats, range=res.x_range)
            if (res.x_axis_label or x_cats or res.x_range)
            else None
        )
        y_axis = (
            AxisData(label=res.y_axis_label, categories=res.y_ticks, range=res.y_range)
            if (res.y_axis_label or res.y_ticks or res.y_range)
            else None
        )
        axes = AxesConfig(x_axis=x_axis, y_axis=y_axis) if (x_axis or y_axis) else None

        data_series: List[DataSeries] = [DataSeries(name=name) for name in res.series_names]
        highlighted = res.fp_reason if not res.is_likely_chart else None

        return ChartData(
            figure_type=res.figure_type,
            title=res.title,
            axes=axes,
            data_series=data_series,
            visual_cues=VisualCues(
                color_palette=res.colors,
                shapes=res.shapes,
                highlighted_element=highlighted,
            ),
            semantic_summary=res.semantic_summary,
        )
