"""Core data schemas for the Chart Processor package."""

from .detection import BoundingBox, DetectionBox, FigureType, SlideLayoutResult
from .chart_data import AxisData, AxesConfig, ChartData, DataSeries, SegmentFigureRecord, VisualCues

__all__ = [
    "BoundingBox",
    "DetectionBox",
    "FigureType",
    "SlideLayoutResult",
    "AxisData",
    "AxesConfig",
    "ChartData",
    "DataSeries",
    "SegmentFigureRecord",
    "VisualCues",
]
