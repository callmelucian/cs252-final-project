"""Pydantic schemas for layout and figure detection."""

from __future__ import annotations

from enum import Enum
from typing import List, Tuple
from pydantic import BaseModel, Field, field_validator


class FigureType(str, Enum):
    """Supported figure and chart categories."""
    BAR_CHART = "bar_chart"
    LINE_PLOT = "line_plot"
    PIE_CHART = "pie_chart"
    SCATTER_PLOT = "scatter_plot"
    FLOWCHART = "flowchart"
    NEURAL_NETWORK = "neural_network"
    DIAGRAM = "diagram"
    TABLE = "table"
    EQUATION = "equation"
    OTHER = "other"


class BoundingBox(BaseModel):
    """Normalized bounding box coordinates [0.0, 1.0]."""
    x1: float = Field(..., ge=0.0, le=1.0, description="Top-left X")
    y1: float = Field(..., ge=0.0, le=1.0, description="Top-left Y")
    x2: float = Field(..., ge=0.0, le=1.0, description="Bottom-right X")
    y2: float = Field(..., ge=0.0, le=1.0, description="Bottom-right Y")

    @field_validator("x2")
    @classmethod
    def validate_x2(cls, v: float, info) -> float:
        x1 = info.data.get("x1", 0.0)
        if v < x1:
            raise ValueError(f"x2 ({v}) cannot be less than x1 ({x1})")
        return v

    @field_validator("y2")
    @classmethod
    def validate_y2(cls, v: float, info) -> float:
        y1 = info.data.get("y1", 0.0)
        if v < y1:
            raise ValueError(f"y2 ({v}) cannot be less than y1 ({y1})")
        return v

    def as_tuple(self) -> Tuple[float, float, float, float]:
        return (self.x1, self.y1, self.x2, self.y2)

    @property
    def area(self) -> float:
        return (self.x2 - self.x1) * (self.y2 - self.y1)


class DetectionBox(BaseModel):
    """A detected figure or layout region."""
    bbox: BoundingBox
    figure_type: FigureType = Field(default=FigureType.DIAGRAM)
    confidence: float = Field(..., ge=0.0, le=1.0)
    label: str = Field(default="figure")


class SlideLayoutResult(BaseModel):
    """Complete layout detection outcome for a slide keyframe."""
    slide_id: str
    has_figure: bool = Field(default=False)
    detections: List[DetectionBox] = Field(default_factory=list)
    processing_time_ms: float = Field(default=0.0)
