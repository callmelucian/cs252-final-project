"""Unit tests for Qwen2-VL extraction interface (Module 3)."""

from PIL import Image
from chart_processor.modules.extractor.engines.qwen_vl import QwenVLExtractor
from chart_processor.schemas.chart_data import ChartData, FigureType


def test_qwen_vl_extractor_interface():
    """Verify QwenVLExtractor extracts structured ChartData."""
    extractor = QwenVLExtractor(model_id="Qwen/Qwen2-VL-2B-Instruct", device="cpu", offline_mode=True)
    # Synthetic 100x100 image
    dummy_crop = Image.new("RGB", (100, 100), color=(100, 150, 200))

    chart_data = extractor.extract_chart_data(dummy_crop, figure_id="test_fig_01")

    assert isinstance(chart_data, ChartData)
    assert chart_data.figure_type in (FigureType.LINE_PLOT, FigureType.DIAGRAM, FigureType.BAR_CHART)
    assert chart_data.title is not None
    assert len(chart_data.visual_cues.color_palette) >= 1
    assert len(chart_data.semantic_summary) > 5
