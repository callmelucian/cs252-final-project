"""Abstract base class for frame curation and occlusion removal."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Tuple
import numpy as np


class BaseFrameCurator(ABC):
    """Abstract interface for selecting or reconstructing an occlusion-free slide frame."""

    @abstractmethod
    def curate_keyframe(
        self,
        candidate_frames: List[np.ndarray],
        segment_id: str = "seg_001",
    ) -> Tuple[np.ndarray, dict]:
        """Process a sequence of sampled frames from a slide segment interval [t_start, t_end].

        Args:
            candidate_frames: List of BGR numpy arrays sampled across the segment.
            segment_id: Identifier for the current segment.

        Returns:
            Tuple of (clean_frame_bgr, curation_metadata).
        """
        pass
