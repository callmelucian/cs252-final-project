"""Standalone CPU-native CV + TinyCLIP + OCR chart extraction package."""

from .analyzer import NativeChartAnalyzer, NativeExtractionResult, extract_native_chart
from .cv_geometry import (
    detect_plot_structure,
    extract_foreground_colors,
    group_chart_tokens,
    is_numeric_tick,
    parse_numeric_value,
)
from .ocr_backends import (
    BaseOCRBackend,
    OCRToken,
    OnnxTREngine,
    RapidOCREngine,
    WinOCREngine,
    create_ocr_engine,
)
from .subtype_classifier import TinyCLIPSubtypeClassifier

__all__ = [
    "NativeChartAnalyzer",
    "NativeExtractionResult",
    "extract_native_chart",
    "BaseOCRBackend",
    "OCRToken",
    "RapidOCREngine",
    "WinOCREngine",
    "OnnxTREngine",
    "create_ocr_engine",
    "TinyCLIPSubtypeClassifier",
    "detect_plot_structure",
    "extract_foreground_colors",
    "group_chart_tokens",
    "is_numeric_tick",
    "parse_numeric_value",
]
