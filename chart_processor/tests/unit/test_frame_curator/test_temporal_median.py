"""Unit tests for temporal median background reconstruction."""

import numpy as np
import pytest
from chart_processor.modules.frame_curator.temporal_median import compute_temporal_median


def test_temporal_median_single_frame():
    """Verify single frame returns the same array unchanged."""
    frame = np.ones((50, 50, 3), dtype=np.uint8) * 128
    res = compute_temporal_median([frame])
    assert np.array_equal(res, frame)


def test_temporal_median_empty_list_raises_error():
    """Verify empty frame list raises ValueError."""
    with pytest.raises(ValueError):
        compute_temporal_median([])


def test_temporal_median_removes_moving_obstacle(synthetic_occluded_frames_sequence, synthetic_bar_chart_slide):
    """Verify that temporal median across 5 frames completely eliminates the moving lecturer block."""
    clean_reconstructed = compute_temporal_median(synthetic_occluded_frames_sequence)

    # In the synthetic sequence, the obstacle moves across frames.
    # At any single pixel location, the clean slide is visible in >= 4 of the 5 frames (>=80% of time).
    # Therefore, the pixel-wise median MUST restore the exact original synthetic bar chart slide!
    diff = np.abs(clean_reconstructed.astype(int) - synthetic_bar_chart_slide.astype(int))

    # Average difference across all pixels should be zero
    mean_diff = np.mean(diff)
    assert mean_diff == pytest.approx(0.0, abs=1e-2)
