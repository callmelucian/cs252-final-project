"""Schema validation and bridge to Segment figure records."""

from __future__ import annotations

import logging
from typing import Dict, Any, List, Optional
from chart_processor.schemas.chart_data import ChartData, SegmentFigureRecord, VisualCues
from chart_processor.schemas.detection import DetectionBox, FigureType
from .text_synthesizer import synthesize_searchable_text

logger = logging.getLogger(__name__)


def build_segment_figure_record(
    figure_id: str,
    detection: DetectionBox,
    chart_data: ChartData,
    extra_metadata: Optional[Dict[str, Any]] = None,
) -> SegmentFigureRecord:
    """Combine detection bounding box and extracted ChartData into a canonical SegmentFigureRecord."""
    bbox_list = [detection.bbox.x1, detection.bbox.y1, detection.bbox.x2, detection.bbox.y2]

    # Synthesize flattened text for BM25 search
    searchable_text = synthesize_searchable_text(chart_data)

    return SegmentFigureRecord(
        figure_id=figure_id,
        figure_type=chart_data.figure_type or detection.figure_type,
        bbox=bbox_list,
        title=chart_data.title,
        data=chart_data,
        visual_cues=chart_data.visual_cues or VisualCues(),
        semantic_summary=chart_data.semantic_summary or "",
        searchable_text=searchable_text,
        metadata=extra_metadata or {},
    )
