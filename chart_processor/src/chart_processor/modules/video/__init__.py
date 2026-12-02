"""Video ingestion and scene-change gating utilities."""

from .ingestor import (
    format_timestamp,
    is_frame_different,
    iter_sampled_video_frames,
    probe_video_metadata,
)

__all__ = [
    "format_timestamp",
    "is_frame_different",
    "iter_sampled_video_frames",
    "probe_video_metadata",
]
