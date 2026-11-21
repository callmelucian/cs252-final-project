"""Temporal median background reconstruction algorithm.

Computes the pixel-wise temporal median across a sequence of candidate frames.
When a lecturer gestures, walks past, or temporarily occludes a static slide,
the moving pixels are statistically rejected as outliers, yielding an occlusion-free
slide canvas using 0 MB of VRAM.
"""

from __future__ import annotations

import logging
from typing import List, Tuple
import numpy as np

logger = logging.getLogger(__name__)


def compute_temporal_median(frames: List[np.ndarray]) -> np.ndarray:
    """Compute the pixel-wise median across a list of frames on CPU.

    Args:
        frames: List of BGR numpy arrays (all must share identical shape HxWxC).

    Returns:
        Occlusion-free BGR numpy array.
    """
    if not frames:
        raise ValueError("Cannot compute temporal median on an empty list of frames.")
    if len(frames) == 1:
        return frames[0]

    first_shape = frames[0].shape
    for idx, f in enumerate(frames[1:], start=1):
        if f.shape != first_shape:
            raise ValueError(f"Frame {idx} shape {f.shape} does not match initial shape {first_shape}")

    # Stack along temporal axis (N, H, W, C)
    stack = np.stack(frames, axis=0)

    # Compute median along time axis (axis 0)
    # Using np.median returns float64 -> cast back to uint8
    median_frame = np.median(stack, axis=0).astype(np.uint8)

    logger.debug(f"Computed temporal median across {len(frames)} frames of shape {first_shape}.")
    return median_frame
