"""Layout detection postprocessor: maps model outputs to normalized DetectionBox schemas."""

from __future__ import annotations

from typing import List, Dict, Any, Optional
from chart_processor.schemas.detection import (
    BoundingBox,
    DetectionBox,
    FigureType,
    SlideLayoutResult,
)

# Canonical mapping from document layout classes to FigureType
CLASS_MAPPING: Dict[str, FigureType] = {
    "chart": FigureType.BAR_CHART,
    "bar_chart": FigureType.BAR_CHART,
    "line_plot": FigureType.LINE_PLOT,
    "line_chart": FigureType.LINE_PLOT,
    "pie_chart": FigureType.PIE_CHART,
    "scatter_plot": FigureType.SCATTER_PLOT,
    "diagram": FigureType.DIAGRAM,
    "flowchart": FigureType.FLOWCHART,
    "neural_network": FigureType.NEURAL_NETWORK,
    "table": FigureType.TABLE,
    "picture": FigureType.DIAGRAM,
    "figure": FigureType.DIAGRAM,
    "formula": FigureType.EQUATION,
    "equation": FigureType.EQUATION,
}


def map_label_to_figure_type(label: str) -> FigureType:
    """Normalize predicted class string into FigureType enum."""
    normalized = label.lower().strip().replace(" ", "_")
    return CLASS_MAPPING.get(normalized, FigureType.DIAGRAM)


def create_slide_layout_result(
    slide_id: str,
    raw_detections: List[Dict[str, Any]],
    target_classes: Optional[List[str]] = None,
    min_confidence: float = 0.45,
    processing_time_ms: float = 0.0,
) -> SlideLayoutResult:
    """Convert raw detection dicts into a validated SlideLayoutResult.

    Args:
        slide_id: Slide identifier.
        raw_detections: List of dicts with 'bbox' (x1, y1, x2, y2), 'label', 'confidence'.
        target_classes: List of allowed classes (e.g. ['chart', 'diagram', 'table']).
        min_confidence: Minimum confidence threshold.
        processing_time_ms: Inference runtime.

    Returns:
        SlideLayoutResult with early-exit flag has_figure.
    """
    if target_classes:
        allowed = {c.lower() for c in target_classes}
    else:
        allowed = None

    valid_boxes: List[DetectionBox] = []
    for item in raw_detections:
        conf = float(item["confidence"])
        if conf < min_confidence:
            continue

        label = str(item["label"]).lower()
        if allowed and label not in allowed:
            continue

        raw_box = item["bbox"]
        bbox = BoundingBox(
            x1=max(0.0, min(1.0, float(raw_box[0]))),
            y1=max(0.0, min(1.0, float(raw_box[1]))),
            x2=max(0.0, min(1.0, float(raw_box[2]))),
            y2=max(0.0, min(1.0, float(raw_box[3]))),
        )

        valid_boxes.append(
            DetectionBox(
                bbox=bbox,
                figure_type=map_label_to_figure_type(label),
                confidence=conf,
                label=label,
            )
        )

    return SlideLayoutResult(
        slide_id=slide_id,
        has_figure=len(valid_boxes) > 0,
        detections=valid_boxes,
        processing_time_ms=processing_time_ms,
    )
