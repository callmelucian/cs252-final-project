"""YOLOv8 Person detection model wrapper for lecturer localization."""

from __future__ import annotations

import logging
from typing import List, Tuple
import numpy as np

logger = logging.getLogger(__name__)


class YOLOPersonDetector:
    """Ultralytics YOLOv8 detector tuned strictly for person (lecturer) localization."""

    def __init__(
        self,
        model_name: str = "yolov8n.pt",
        device: str = "cpu",
        conf_threshold: float = 0.35,
    ):
        self.model_name = model_name
        self.device = device
        self.conf_threshold = conf_threshold
        self._model = None

    def _load_model(self):
        if self._model is None:
            try:
                from ultralytics import YOLO
                self._model = YOLO(self.model_name)
                logger.info(f"Loaded YOLO person detector ({self.model_name}) on device={self.device}")
            except Exception as e:
                logger.warning(f"Could not load YOLO model '{self.model_name}': {e}. Falling back to empty detections.")
                self._model = None

    def detect_persons(self, frame_bgr: np.ndarray) -> List[Tuple[float, float, float, float]]:
        """Detect person bounding boxes normalized to [0.0, 1.0].

        Returns:
            List of (x1, y1, x2, y2) normalized coordinates.
        """
        self._load_model()
        if self._model is None:
            return []

        h, w = frame_bgr.shape[:2]
        # Run inference filtering for class 0 (person in COCO)
        results = self._model(
            frame_bgr,
            classes=[0],
            conf=self.conf_threshold,
            device=self.device,
            verbose=False,
        )

        boxes: List[Tuple[float, float, float, float]] = []
        for r in results:
            if r.boxes is not None:
                for b in r.boxes.xyxy.cpu().numpy():
                    # Normalize to [0, 1]
                    x1 = max(0.0, min(1.0, float(b[0]) / w))
                    y1 = max(0.0, min(1.0, float(b[1]) / h))
                    x2 = max(0.0, min(1.0, float(b[2]) / w))
                    y2 = max(0.0, min(1.0, float(b[3]) / h))
                    boxes.append((x1, y1, x2, y2))

        return boxes
