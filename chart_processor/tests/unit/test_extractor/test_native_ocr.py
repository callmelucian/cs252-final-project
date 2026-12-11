"""Unit tests for standalone native_extractor module and Option 1 NativeOCRExtractor adapter."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from chart_processor.modules.extractor import (
    DePlotExtractor,
    NativeOCRExtractor,
    QwenVLExtractor,
    SmolVLMExtractor,
    create_extractor,
)
from chart_processor.modules.native_extractor import (
    BaseOCRBackend,
    NativeChartAnalyzer,
    NativeExtractionResult,
    OCRToken,
    detect_plot_structure,
    extract_foreground_colors,
    extract_native_chart,
    group_chart_tokens,
)
from chart_processor.modules.native_extractor.ocr_backends import (
    extract_left_margin_rotated_tokens,
)
from chart_processor.modules.schema_bridge.text_synthesizer import synthesize_searchable_text
from chart_processor.schemas.chart_data import ChartData
from chart_processor.schemas.detection import FigureType


def _make_synthetic_bar_chart_bgr(width: int = 640, height: int = 400) -> np.ndarray:
    """Create a dark-background chart with white axes and cyan/orange bars."""
    img = np.zeros((height, width, 3), dtype=np.uint8)
    # Draw crisp white axes
    cv2.line(img, (80, 60), (80, 330), (240, 240, 240), 2)
    cv2.line(img, (80, 330), (580, 330), (240, 240, 240), 2)
    # Cyan and orange vertical bars (BGR)
    bars = [
        (120, 210, 170, 328, (235, 200, 50)),   # cyan
        (210, 140, 260, 328, (235, 200, 50)),   # cyan
        (300, 180, 350, 328, (40, 140, 250)),   # orange
        (390, 100, 440, 328, (235, 200, 50)),   # cyan
    ]
    for x1, y1, x2, y2, color in bars:
        cv2.rectangle(img, (x1, y1), (x2, y2), color, -1)
    return img


def test_cv_geometry_colors_and_plot_box():
    """Standalone CV geometry extracts dark-bg colors, axes plot_box, and bars."""
    bgr = _make_synthetic_bar_chart_bgr()
    colors = extract_foreground_colors(bgr)
    cv_cues = detect_plot_structure(bgr)

    assert "cyan" in colors
    assert cv_cues["plot_box"] is not None
    px1, py1, px2, py2 = cv_cues["plot_box"]
    assert 60 <= px1 <= 95
    assert 50 <= py1 <= 80
    assert px2 >= 500
    assert py2 >= 315
    assert cv_cues["has_bars"] is True
    assert "bars" in cv_cues["shapes"]


def test_group_chart_tokens_keeps_top_tick_out_of_title():
    """Verify left-edge top Y ticks like '30' do not pollute the chart title."""
    tokens = [
        OCRToken(text="Prime Counting Growth", bbox=(200, 15, 450, 40)),
        OCRToken(text="30", bbox=(45, 52, 70, 70)),
        OCRToken(text="20", bbox=(45, 150, 70, 168)),
        OCRToken(text="10", bbox=(45, 240, 70, 258)),
        OCRToken(text="value", bbox=(10, 140, 30, 200), source="rotated_y"),
        OCRToken(text="0", bbox=(75, 342, 90, 360)),
        OCRToken(text="50", bbox=(310, 342, 340, 360)),
        OCRToken(text="100", bbox=(550, 342, 585, 360)),
        OCRToken(text="x", bbox=(320, 368, 338, 388)),
        OCRToken(text="J(x)", bbox=(120, 95, 165, 118)),
        OCRToken(text="pi(x)", bbox=(120, 125, 170, 148)),
        OCRToken(text="二", bbox=(105, 95, 118, 115)),
        OCRToken(text="区", bbox=(250, 20, 270, 38)),
    ]
    grouped = group_chart_tokens(tokens, w=640, h=400, plot_box=(80, 60, 580, 330))

    assert grouped["title"] == "Prime Counting Growth"
    assert grouped["y_axis_label"] == "value"
    assert grouped["y_range"] == [10.0, 30.0]
    assert grouped["x_axis_label"] == "x"
    assert grouped["x_range"] == [0.0, 100.0]
    assert "J(x)" in grouped["series_names"]
    assert "pi(x)" in grouped["series_names"]
    assert "二" not in grouped["series_names"]
    assert "区" not in (grouped["title"] or "")


def test_standalone_analyzer_and_convenience_fn_offline():
    """Standalone analyzer runs cleanly with zero VLM dependencies."""
    bgr = _make_synthetic_bar_chart_bgr()
    res = extract_native_chart(bgr, figure_id="standalone_01", ocr_engine="none", offline_mode=True)

    assert isinstance(res, NativeExtractionResult)
    assert res.figure_id == "standalone_01"
    assert res.figure_type == FigureType.BAR_CHART
    assert "cyan" in res.colors
    assert res.is_likely_chart is True
    assert "total_ms" in res.timings_ms
    dumped = res.to_dict()
    assert dumped["figure_type"] == "bar_chart"


def test_rotated_y_margin_mapping():
    """Verify rotated left-margin OCR maps vertical non-numeric labels cleanly."""

    class _MockRotOCR(BaseOCRBackend):
        name = "mock"

        def predict_bgr(self, bgr: np.ndarray):
            return [
                OCRToken(text="30", bbox=(20, 20, 45, 45)),
                OCRToken(text="Im(s)", bbox=(100, 18, 175, 48)),
            ]

    bgr = _make_synthetic_bar_chart_bgr()
    rot_tokens = extract_left_margin_rotated_tokens(_MockRotOCR(), bgr, plot_box=(80, 60, 580, 330))
    assert len(rot_tokens) == 1
    assert rot_tokens[0].text == "Im(s)"
    assert rot_tokens[0].source == "rotated_y"


def test_create_extractor_factory_variants():
    """Factory creates native CPU extractors and legacy VLM extractors by name."""
    assert isinstance(create_extractor("native-ocr", offline_mode=True), NativeOCRExtractor)
    assert isinstance(create_extractor("winocr", offline_mode=True), NativeOCRExtractor)
    assert isinstance(create_extractor("onnxtr", offline_mode=True), NativeOCRExtractor)
    assert isinstance(create_extractor("smol-vlm", offline_mode=True), SmolVLMExtractor)
    assert isinstance(create_extractor("deplot"), DePlotExtractor)
    assert isinstance(create_extractor("qwen2-vl", offline_mode=True), QwenVLExtractor)


def test_native_ocr_extractor_maps_to_chart_data_and_searchable_text():
    """Option 1 BaseExtractor wrapper maps NativeExtractionResult into canonical ChartData."""

    class _MockChartOCR(BaseOCRBackend):
        name = "mock"

        def predict_bgr(self, bgr: np.ndarray):
            return [
                OCRToken(text="Model Accuracy Benchmark", bbox=(160, 15, 480, 42)),
                OCRToken(text="Accuracy", bbox=(12, 160, 50, 220)),
                OCRToken(text="ResNet", bbox=(115, 345, 175, 368)),
                OCRToken(text="ViT", bbox=(215, 345, 255, 368)),
                OCRToken(text="Baseline", bbox=(120, 95, 200, 118)),
            ]

    extractor = NativeOCRExtractor(ocr_engine="rapidocr", device="cpu", offline_mode=True)
    extractor.analyzer._ocr = _MockChartOCR()

    pil_crop = Image.fromarray(cv2.cvtColor(_make_synthetic_bar_chart_bgr(), cv2.COLOR_BGR2RGB))
    chart_data = extractor.extract_chart_data(pil_crop, figure_id="fig_test")

    assert isinstance(chart_data, ChartData)
    assert chart_data.figure_type == FigureType.BAR_CHART
    assert chart_data.title == "Model Accuracy Benchmark"
    assert chart_data.axes is not None
    assert chart_data.axes.y_axis.label == "Accuracy"
    assert "ResNet" in chart_data.axes.x_axis.categories
    assert [s.name for s in chart_data.data_series] == ["Baseline"]

    searchable = synthesize_searchable_text(chart_data)
    assert "Model Accuracy Benchmark" in searchable
    assert "Accuracy" in searchable
    assert "ResNet" in searchable
    assert "Baseline" in searchable


def test_real_rapidocr_smoke_on_rendered_chart():
    """Smoke test real RapidOCR CPU path when rapidocr-onnxruntime is installed."""
    import importlib.util

    if importlib.util.find_spec("rapidocr_onnxruntime") is None:
        return

    bgr = _make_synthetic_bar_chart_bgr()
    cv2.putText(bgr, "Sales Growth", (180, 38), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
    cv2.putText(bgr, "Q1", (130, 360), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
    cv2.putText(bgr, "Q2", (220, 360), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)

    analyzer = NativeChartAnalyzer(ocr_engine="rapidocr", device="cpu", use_clip_subtype=False)
    res = analyzer.analyze(bgr, figure_id="smoke_real_ocr")
    texts = " ".join(t.text for t in res.all_tokens)
    assert "Sales" in texts
    assert res.figure_type == FigureType.BAR_CHART
