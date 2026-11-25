"""Orchestrator for frame curation and occlusion filtering."""

from __future__ import annotations

import logging
from typing import List, Tuple, Dict, Any, Optional
import numpy as np

from .base import BaseFrameCurator
from .temporal_median import compute_temporal_median
from .occlusion_scorer import calculate_occlusion_ratio, rank_frames_by_occlusion
from .models.yolo_person import YOLOPersonDetector

logger = logging.getLogger(__name__)


class FrameCurator(BaseFrameCurator):
    """Orchestrates candidate frame selection and obstacle removal."""

    def __init__(
        self,
        method: str = "auto",
        person_detector: Optional[YOLOPersonDetector] = None,
        offload_to_cpu: bool = True,
    ):
        self.method = method.lower()
        self.person_detector = person_detector
        self.offload_to_cpu = offload_to_cpu

    def curate_keyframe(
        self,
        candidate_frames: List[np.ndarray],
        segment_id: str = "seg_001",
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        """Select or synthesize the optimal unobstructed slide frame."""
        if not candidate_frames:
            raise ValueError("candidate_frames cannot be empty.")
        if len(candidate_frames) == 1:
            return candidate_frames[0], {
                "segment_id": segment_id,
                "strategy": "single_frame",
                "selected_index": 0,
                "occlusion_score": 0.0,
            }

        if self.method == "temporal-median":
            clean_frame = compute_temporal_median(candidate_frames)
            return clean_frame, {
                "segment_id": segment_id,
                "strategy": "temporal_median",
                "num_frames": len(candidate_frames),
            }

        elif self.method == "last-frame":
            last_idx = len(candidate_frames) - 1
            return candidate_frames[last_idx], {
                "segment_id": segment_id,
                "strategy": "last_frame",
                "selected_index": last_idx,
            }

        elif self.method in ("occlusion-score", "auto"):
            if self.person_detector is not None:
                occlusions = []
                for idx, f in enumerate(candidate_frames):
                    person_boxes = self.person_detector.detect_persons(f)
                    occ = calculate_occlusion_ratio(person_boxes)
                    occlusions.append(occ)

                ranked_indices = rank_frames_by_occlusion(occlusions)
                best_idx = ranked_indices[0]
                best_score = occlusions[best_idx]

                # If occlusion is low or zero, use the best frame directly
                if best_score < 0.05 or self.method == "occlusion-score":
                    return candidate_frames[best_idx], {
                        "segment_id": segment_id,
                        "strategy": "occlusion_score",
                        "selected_index": best_idx,
                        "occlusion_score": best_score,
                    }

            # In auto mode, if person is persistent, fall back to temporal median
            try:
                median_frame = compute_temporal_median(candidate_frames)
                return median_frame, {
                    "segment_id": segment_id,
                    "strategy": "auto_fallback_temporal_median",
                    "num_frames": len(candidate_frames),
                }
            except Exception as e:
                logger.warning(f"Temporal median fallback failed: {e}; returning last frame.")
                last_idx = len(candidate_frames) - 1
                return candidate_frames[last_idx], {
                    "segment_id": segment_id,
                    "strategy": "fallback_last_frame",
                    "selected_index": last_idx,
                }

        else:
            raise ValueError(f"Unknown curator method: {self.method}")
