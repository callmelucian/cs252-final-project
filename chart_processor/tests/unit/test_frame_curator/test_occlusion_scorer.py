"""Unit tests for lecturer occlusion scoring and frame ranking."""

from chart_processor.modules.frame_curator.occlusion_scorer import (
    calculate_occlusion_ratio,
    compute_box_area,
    compute_intersection_area,
    rank_frames_by_occlusion,
)


def test_intersection_area():
    """Verify intersection area computation between two boxes."""
    box_a = (0.0, 0.0, 0.5, 0.5)  # Area 0.25
    box_b = (0.25, 0.25, 0.75, 0.75)  # Overlap is [0.25, 0.25] to [0.5, 0.5], area 0.25 * 0.25 = 0.0625
    assert compute_intersection_area(box_a, box_b) == 0.0625

    # Disjoint boxes
    box_c = (0.6, 0.6, 1.0, 1.0)
    assert compute_intersection_area(box_a, box_c) == 0.0


def test_occlusion_ratio_calculation():
    """Verify occlusion ratio calculation over target area."""
    target_box = (0.0, 0.0, 1.0, 1.0)  # Area 1.0
    person_box = (0.2, 0.2, 0.4, 0.7)  # Width 0.2, Height 0.5 -> Area 0.10

    ratio = calculate_occlusion_ratio([person_box], target_box)
    assert round(ratio, 4) == 0.1000


def test_rank_frames_by_occlusion():
    """Verify frames are ranked by lowest occlusion first, breaking ties with latest frame index."""
    # Frame 0: 40% occlusion, Frame 1: 0% occlusion, Frame 2: 0% occlusion, Frame 3: 15% occlusion
    occlusion_scores = [0.40, 0.0, 0.0, 0.15]
    ranked = rank_frames_by_occlusion(occlusion_scores)

    # Frame 1 and Frame 2 both have 0% occlusion -> Frame 2 should be preferred over Frame 1 (tie-breaker for animations)
    assert ranked[0] == 2
    assert ranked[1] == 1
    assert ranked[2] == 3
    assert ranked[3] == 0
