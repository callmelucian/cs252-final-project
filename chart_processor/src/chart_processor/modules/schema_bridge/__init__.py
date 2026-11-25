"""Schema bridge module for Segment integration and text synthesis."""

from .validator import build_segment_figure_record
from .text_synthesizer import synthesize_searchable_text
from .embedder import ChartEmbedder

__all__ = [
    "build_segment_figure_record",
    "synthesize_searchable_text",
    "ChartEmbedder",
]
