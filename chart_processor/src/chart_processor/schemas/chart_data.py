"""Pydantic schemas for extracted chart data and downstream index integration."""

from __future__ import annotations

from typing import List, Optional, Union, Dict, Any
from pydantic import BaseModel, Field
from .detection import BoundingBox, FigureType


class AxisData(BaseModel):
    """Specification for a single chart axis."""
    label: Optional[str] = Field(default=None, description="Axis label or unit title")
    unit: Optional[str] = Field(default=None, description="Measurement unit (e.g. %, ms, count)")
    categories: List[str] = Field(default_factory=list, description="Discrete category labels")
    range: Optional[List[Union[float, int]]] = Field(default=None, description="[min, max] range")


class AxesConfig(BaseModel):
    """Configuration of chart coordinate axes."""
    x_axis: Optional[AxisData] = Field(default=None)
    y_axis: Optional[AxisData] = Field(default=None)


class DataSeries(BaseModel):
    """A named sequence of numerical or categorical data points."""
    name: str = Field(default="Series 1")
    values: List[Union[float, int, str]] = Field(default_factory=list)


class VisualCues(BaseModel):
    """Salient visual attributes (colors, shapes, highlights) for prompt matching."""
    color_palette: List[str] = Field(default_factory=list, description="Dominant colors observed")
    highlighted_element: Optional[str] = Field(default=None, description="Callouts, red bars, emphasized items")
    shapes: List[str] = Field(default_factory=list, description="Visual primitives: bars, bell curve, triangle")


class ChartData(BaseModel):
    """Structured information extracted from a chart or diagram."""
    figure_type: FigureType = Field(default=FigureType.DIAGRAM)
    title: Optional[str] = Field(default=None, description="Chart or diagram title")
    axes: Optional[AxesConfig] = Field(default=None)
    data_series: List[DataSeries] = Field(default_factory=list)
    visual_cues: VisualCues = Field(default_factory=VisualCues)
    semantic_summary: str = Field(default="", description="1-2 sentence high-level summary")
    raw_markdown_table: Optional[str] = Field(default=None, description="DePlot tabular markdown if available")


class SegmentFigureRecord(BaseModel):
    """Final canonical figure record stored in the video Segment index."""
    figure_id: str
    figure_type: FigureType
    bbox: List[float] = Field(..., description="[x1, y1, x2, y2] normalized")
    title: Optional[str] = None
    data: Optional[ChartData] = None
    visual_cues: VisualCues = Field(default_factory=VisualCues)
    semantic_summary: str = ""
    searchable_text: str = Field(
        ...,
        description="Flattened textual string for BM25 lexical search and vector embedding"
    )
    metadata: Dict[str, Any] = Field(default_factory=dict)
