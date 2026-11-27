"""Layout detection preprocessor: downscales frame on CPU to preserve VRAM."""

from __future__ import annotations

from typing import Tuple
import cv2
import numpy as np


def preprocess_for_detection(
    frame_bgr: np.ndarray,
    max_size: int = 640,
) -> Tuple[np.ndarray, float]:
    """Downscale frame on CPU to max dimension, returning scaled frame and scale factor.

    Args:
        frame_bgr: Full-resolution input frame.
        max_size: Maximum allowed dimension (default 640).

    Returns:
        Tuple of (scaled_frame_bgr, scale_ratio).
    """
    h, w = frame_bgr.shape[:2]
    longest_edge = max(h, w)
    if longest_edge <= max_size:
        return frame_bgr, 1.0

    scale = max_size / float(longest_edge)
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))

    scaled_frame = cv2.resize(frame_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return scaled_frame, scale
