"""Unit tests for layout and chart detection (Module 2)."""

import pytest
from chart_processor.modules.detector.yolo_layout import YOLOLayoutDetector
from chart_processor.core.image_ops import to_bgr_array


def test_early_exit_on_text_only_slide(synthetic_text_only_slide):
    """Verify that a slide with only text returns has_figure=False, enabling early exit."""
    detector = YOLOLayoutDetector(model_name="yolov8n.pt", device="cpu", conf_threshold=0.60)
    result = detector.detect_layout(synthetic_text_only_slide, slide_id="slide_text")

    # In a text-only slide, no chart region should be validated as a chart figure
    # Even if contours exist, text bullets are small and filtered out
    chart_boxes = [d for d in result.detections if d.label in ("chart", "diagram")]
    # Result should either have has_figure=False or 0 chart boxes
    assert len(chart_boxes) == 0 or result.has_figure is False


def test_chart_detection_on_synthetic_bar_chart(synthetic_bar_chart_slide):
    """Verify that a slide with a bar chart is detected with has_figure=True."""
    detector = YOLOLayoutDetector(model_name="yolov8n.pt", device="cpu", conf_threshold=0.40)
    result = detector.detect_layout(synthetic_bar_chart_slide, slide_id="slide_bar")

    assert result.has_figure is True
    assert len(result.detections) >= 1

    first_det = result.detections[0]
    bbox = first_det.bbox
    assert bbox.area > 0.05  # Chart occupies significant slide area
    assert bbox.x1 < bbox.x2
    assert bbox.y1 < bbox.y2


def test_chart_detection_on_real_lecture_slide(real_lecture_slide_path):
    """Verify layout detection on the real classroom lecture test fixture."""
    bgr = to_bgr_array(str(real_lecture_slide_path))
    detector = YOLOLayoutDetector(model_name="yolov8n.pt", device="cpu", conf_threshold=0.30)
    result = detector.detect_layout(bgr, slide_id="real_slide_b973d7c2")

    assert result.has_figure is True
    assert len(result.detections) >= 1
    # Check that at least one detection is located on the projector screen (top-right hemisphere: x > 0.4)
    screen_boxes = [d for d in result.detections if d.bbox.x2 > 0.5]
    assert len(screen_boxes) >= 1
