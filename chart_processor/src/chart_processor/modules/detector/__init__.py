"""Layout detection and localization module."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from .base import BaseDetector
from .preprocessor import preprocess_for_detection
from .postprocessor import create_slide_layout_result, map_label_to_figure_type
from .yolo_layout import YOLOLayoutDetector
from .pp_doclayout import PPDocLayoutDetector
from .two_stage import TwoStageChartDetector


def create_detector(
    detector_model: str = "yolo",
    device: str = "cpu",
    conf_threshold: float = 0.45,
    target_classes: Optional[List[str]] = None,
    max_detection_size: int = 640,
) -> BaseDetector:
    """Factory to switch cleanly between detection strategies.

    Supported `detector_model` values:
      - 'yolo': Default YOLOLayoutDetector (yolov8n.pt + heuristic fallback).
      - 'doclaynet': YOLOLayoutDetector using yolov8n_doclaynet.pt (no heuristic).
      - 'pp-doclayout': Strategy 1 (PaddlePaddle/PP-DocLayoutV3_safetensors).
      - 'two-stage': Strategy 2 (DocLayNet/COCO proposal + TinyCLIP verifier).
    """
    key = detector_model.strip().lower()
    if key in ("pp-doclayout", "pp-doclayoutv3", "strategy1"):
        return PPDocLayoutDetector(
            device=device,
            conf_threshold=min(conf_threshold, 0.35),
            target_classes=target_classes or ["chart", "table"],
            input_size=800 if device == "cuda" else max_detection_size,
        )
    if key in ("two-stage", "twostage", "tinyclip", "strategy2"):
        return TwoStageChartDetector(
            device=device,
            chart_prob_threshold=min(conf_threshold, 0.35),
            max_detection_size=max_detection_size,
            target_classes=target_classes or ["chart", "diagram", "table", "figure"],
        )
    if key == "doclaynet":
        doc_path = Path(__file__).resolve().parents[4] / "models" / "yolov8n_doclaynet.pt"
        det = YOLOLayoutDetector(
            model_name=str(doc_path) if doc_path.exists() else "yolov8n_doclaynet.pt",
            device=device,
            conf_threshold=min(conf_threshold, 0.30),
            target_classes=["picture", "table", "chart", "diagram", "figure"],
            max_detection_size=max_detection_size,
        )
        det._heuristic_chart_detection = lambda *a, **kw: []
        return det
    return YOLOLayoutDetector(
        model_name="yolov8n.pt",
        device=device,
        conf_threshold=conf_threshold,
        target_classes=target_classes,
        max_detection_size=max_detection_size,
    )


__all__ = [
    "BaseDetector",
    "preprocess_for_detection",
    "create_slide_layout_result",
    "map_label_to_figure_type",
    "YOLOLayoutDetector",
    "PPDocLayoutDetector",
    "TwoStageChartDetector",
    "create_detector",
]
