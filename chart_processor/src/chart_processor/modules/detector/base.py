"""Abstract base class for slide layout and chart detection."""

from __future__ import annotations

from abc import ABC, abstractmethod
import numpy as np
from chart_processor.schemas.detection import SlideLayoutResult


class BaseDetector(ABC):
    """Abstract interface for detecting charts and document layout elements."""

    @abstractmethod
    def detect_layout(
        self,
        frame_bgr: np.ndarray,
        slide_id: str = "slide_001",
    ) -> SlideLayoutResult:
        """Detect visual elements in a slide frame.

        Args:
            frame_bgr: Uncompressed slide frame in BGR format.
            slide_id: Unique identifier for the slide.

        Returns:
            SlideLayoutResult containing normalized bounding boxes, categories, and early-exit flag.
        """
        pass
