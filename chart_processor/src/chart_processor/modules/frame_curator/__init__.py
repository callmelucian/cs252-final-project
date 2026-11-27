"""Frame curation module for occlusion removal and clean keyframe selection."""

from .base import BaseFrameCurator
from .temporal_median import compute_temporal_median
from .occlusion_scorer import (
    calculate_occlusion_ratio,
    compute_box_area,
    compute_intersection_area,
    rank_frames_by_occlusion,
)
from .selector import FrameCurator

__all__ = [
    "BaseFrameCurator",
    "compute_temporal_median",
    "calculate_occlusion_ratio",
    "compute_box_area",
    "compute_intersection_area",
    "rank_frames_by_occlusion",
    "FrameCurator",
]
