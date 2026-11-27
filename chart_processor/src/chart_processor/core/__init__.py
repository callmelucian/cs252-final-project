"""Core foundational utilities for memory management, image manipulation, and exceptions."""

from .exceptions import (
    ChartProcessorError,
    DetectionError,
    ExtractionError,
    SchemaValidationError,
    VRAMExceededError,
)
from .memory import clear_cuda_cache, get_vram_status, setup_vram_guardrail
from .image_ops import (
    annotate_detections,
    get_detection_frame,
    prepare_chart_crop,
    to_bgr_array,
    to_rgb_image,
)

__all__ = [
    "ChartProcessorError",
    "DetectionError",
    "ExtractionError",
    "SchemaValidationError",
    "VRAMExceededError",
    "setup_vram_guardrail",
    "clear_cuda_cache",
    "get_vram_status",
    "get_detection_frame",
    "prepare_chart_crop",
    "annotate_detections",
    "to_bgr_array",
    "to_rgb_image",
]
