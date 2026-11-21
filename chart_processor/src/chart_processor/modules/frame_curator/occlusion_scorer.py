"""Lecturer occlusion scoring and frame ranking utilities.

Calculates the intersection ratio between detected lecturer (person) bounding boxes
and the slide / chart region to identify the frame with minimum obstruction.
"""

from __future__ import annotations

from typing import List, Tuple, Dict, Any
import numpy as np


def compute_intersection_area(
    box_a: Tuple[float, float, float, float],
    box_b: Tuple[float, float, float, float],
) -> float:
    """Calculate the intersection area between two normalized boxes (x1, y1, x2, y2)."""
    x_left = max(box_a[0], box_b[0])
    y_top = max(box_a[1], box_b[1])
    x_right = min(box_a[2], box_b[2])
    y_bottom = min(box_a[3], box_b[3])

    if x_right <= x_left or y_bottom <= y_top:
        return 0.0

    return (x_right - x_left) * (y_bottom - y_top)


def compute_box_area(box: Tuple[float, float, float, float]) -> float:
    """Calculate the area of a normalized bounding box."""
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def calculate_occlusion_ratio(
    person_boxes: List[Tuple[float, float, float, float]],
    target_box: Tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
) -> float:
    """Calculate what fraction of the target region is occluded by person boxes.

    Args:
        person_boxes: List of normalized (x1, y1, x2, y2) person bounding boxes.
        target_box: The slide or chart region of interest (default entire canvas [0, 0, 1, 1]).

    Returns:
        Float ratio in [0.0, 1.0] representing the occluded fraction.
    """
    target_area = compute_box_area(target_box)
    if target_area <= 0.0 or not person_boxes:
        return 0.0

    # Sum intersection areas (bounded to target_area)
    total_occluded_area = 0.0
    for p_box in person_boxes:
        total_occluded_area += compute_intersection_area(p_box, target_box)

    return min(1.0, total_occluded_area / target_area)


def rank_frames_by_occlusion(
    frame_occlusions: List[float],
) -> List[int]:
    """Return indices of candidate frames sorted from least occluded to most occluded.

    In case of ties (e.g. multiple frames with 0.0 occlusion), prefer later frames
    because lecture slides build progressively (animations add elements over time).
    """
    # Sort key: (occlusion_score ASC, index DESC)
    indexed = list(enumerate(frame_occlusions))
    indexed.sort(key=lambda x: (x[1], -x[0]))
    return [idx for idx, _ in indexed]
