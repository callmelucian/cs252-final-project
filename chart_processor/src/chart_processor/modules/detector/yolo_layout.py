"""YOLO Layout and Chart detector implementation."""

from __future__ import annotations

import logging
import time
from typing import List, Dict, Any, Optional
import cv2
import numpy as np

from .base import BaseDetector
from .preprocessor import preprocess_for_detection
from .postprocessor import create_slide_layout_result
from chart_processor.schemas.detection import SlideLayoutResult

logger = logging.getLogger(__name__)


class YOLOLayoutDetector(BaseDetector):
    """Layout detector using YOLOv8 DocLayNet or heuristic fallback."""

    def __init__(
        self,
        model_name: str = "yolov8n.pt",
        device: str = "cpu",
        conf_threshold: float = 0.45,
        target_classes: Optional[List[str]] = None,
        max_detection_size: int = 640,
    ):
        self.model_name = model_name
        self.device = device
        self.conf_threshold = conf_threshold
        self.target_classes = target_classes or ["chart", "diagram", "table", "figure", "picture"]
        self.max_detection_size = max_detection_size
        self._model = None

    def _load_model(self):
        if self._model is None:
            try:
                from ultralytics import YOLO
                self._model = YOLO(self.model_name)
                logger.info(f"Loaded YOLO layout detector '{self.model_name}' on device={self.device}")
            except Exception as e:
                logger.warning(f"Could not load YOLO model '{self.model_name}': {e}. Using heuristic layout detector.")
                self._model = None

    def detect_layout(
        self,
        frame_bgr: np.ndarray,
        slide_id: str = "slide_001",
    ) -> SlideLayoutResult:
        """Detect chart/diagram bounding boxes on the slide.

        Applies CPU downscaling to max_detection_size (640px) to prevent VRAM spikes.
        """
        start_time = time.perf_counter()
        orig_h, orig_w = frame_bgr.shape[:2]

        # CPU downsampling for layout detection
        scaled_frame, scale = preprocess_for_detection(frame_bgr, max_size=self.max_detection_size)
        scaled_h, scaled_w = scaled_frame.shape[:2]

        self._load_model()
        raw_detections: List[Dict[str, Any]] = []
        screen_boxes: List[Tuple[int, int, int, int]] = []

        if self._model is not None:
            results = self._model(
                scaled_frame,
                conf=self.conf_threshold,
                device=self.device,
                verbose=False,
            )
            for r in results:
                if r.boxes is not None:
                    boxes = r.boxes.xyxy.cpu().numpy()
                    confs = r.boxes.conf.cpu().numpy()
                    classes = r.boxes.cls.cpu().numpy()
                    names = r.names

                    for b, c, cl in zip(boxes, confs, classes):
                        label = names.get(int(cl), "figure").lower()
                        # Track presentation screen detections (TV / monitor) for classroom recordings
                        if label in ("tv", "screen", "monitor") and float(c) > 0.35:
                            screen_boxes.append((int(b[0]), int(b[1]), int(b[2]), int(b[3])))

                        # Normalize coordinates
                        x1 = max(0.0, min(1.0, float(b[0]) / scaled_w))
                        y1 = max(0.0, min(1.0, float(b[1]) / scaled_h))
                        x2 = max(0.0, min(1.0, float(b[2]) / scaled_w))
                        y2 = max(0.0, min(1.0, float(b[3]) / scaled_h))
                        raw_detections.append({
                            "bbox": (x1, y1, x2, y2),
                            "confidence": float(c),
                            "label": label,
                        })

        # If YOLO returned no chart/figure boxes (e.g. standard COCO model without DocLayNet weights),
        # run intelligent chart detection to find visual figures and plots
        has_chart_or_figure = any(
            d.get("label", "").lower() in ("chart", "diagram", "figure", "picture", "table")
            for d in raw_detections
        )
        if not has_chart_or_figure:
            heuristic_boxes = self._heuristic_chart_detection(scaled_frame, screen_boxes=screen_boxes)
            raw_detections.extend(heuristic_boxes)

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        return create_slide_layout_result(
            slide_id=slide_id,
            raw_detections=raw_detections,
            target_classes=self.target_classes,
            min_confidence=self.conf_threshold,
            processing_time_ms=elapsed_ms,
        )

    def _heuristic_chart_detection(
        self,
        image_bgr: np.ndarray,
        screen_boxes: Optional[List[Tuple[int, int, int, int]]] = None,
    ) -> List[Dict[str, Any]]:
        """Intelligent chart/plot localization on slide canvas or presentation display."""
        h, w = image_bgr.shape[:2]

        # 1. Localize Presentation Canvas (handles lecture hall cameras recording a projector/TV)
        sx1, sy1, sx2, sy2 = 0, 0, w, h
        if screen_boxes:
            # Pick largest detected presentation screen
            largest_screen = max(screen_boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
            if (largest_screen[2] - largest_screen[0]) > 0.20 * w:
                sx1, sy1, sx2, sy2 = largest_screen
        else:
            # Fallback: check for large bright projection screen
            gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
            thresh = cv2.threshold(gray, 180, 255, cv2.THRESH_BINARY)[1]
            cnts, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for c in cnts:
                if cv2.contourArea(c) > 0.15 * h * w:
                    bx, by, bw, bh = cv2.boundingRect(c)
                    sx1, sy1, sx2, sy2 = bx, by, bx + bw, by + bh
                    break

        sub = image_bgr[sy1:sy2, sx1:sx2]
        sub_h, sub_w = sub.shape[:2]
        if sub_h < 40 or sub_w < 40:
            return []

        sub_area = float(sub_h * sub_w)

        # 2. Extract visual plot marks (chromatic plot elements like curves, bars, pie slices)
        hsv = cv2.cvtColor(sub, cv2.COLOR_BGR2HSV)
        sat = hsv[:, :, 1]
        color_mask = (sat > 35).astype(np.uint8) * 255
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        color_mask = cv2.morphologyEx(color_mask, cv2.MORPH_OPEN, kernel)
        color_mask = cv2.morphologyEx(color_mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9)))

        cnts, _ = cv2.findContours(color_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        chart_candidates = []

        for c in cnts:
            bx, by, bw, bh = cv2.boundingRect(c)
            # Filter out full screen outer borders
            if bw > 0.85 * sub_w or bh > 0.85 * sub_h:
                continue
            area = cv2.contourArea(c)
            # Charts typically occupy between 2% and 65% of the slide canvas
            if 0.015 * sub_area < area < 0.65 * sub_area:
                aspect = bw / float(bh)
                # Filter out extreme single line text ribbons
                if 0.15 < aspect < 5.0:
                    chart_candidates.append((bx, by, bw, bh, area))

        # 3. Fallback to 2D edge contours if monochrome (grayscale plots)
        if not chart_candidates:
            gray_sub = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray_sub, 50, 150)
            dilated = cv2.dilate(edges, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)), iterations=2)
            edge_cnts, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for c in edge_cnts:
                bx, by, bw, bh = cv2.boundingRect(c)
                # Ignore top 15% header title text
                if by < 0.12 * sub_h and bh < 0.15 * sub_h:
                    continue
                if bw > 0.85 * sub_w or bh > 0.85 * sub_h:
                    continue
                area = cv2.contourArea(c)
                if 0.04 * sub_area < area < 0.60 * sub_area:
                    aspect = bw / float(bh)
                    if 0.4 < aspect < 3.0:
                        chart_candidates.append((bx, by, bw, bh, area))

        if not chart_candidates:
            return []

        # Group all detected chart marks (like multiple bars in a bar chart or curve elements)
        min_x = min(c[0] for c in chart_candidates)
        min_y = min(c[1] for c in chart_candidates)
        max_x = max(c[0] + c[2] for c in chart_candidates)
        max_y = max(c[1] + c[3] for c in chart_candidates)
        bx = min_x
        by = min_y
        bw = max_x - min_x
        bh = max_y - min_y

        # Expand padding to encompass coordinate axes and labels
        pad_l = int(bw * 0.18)
        pad_r = int(bw * 0.14)
        pad_t = int(bh * 0.20)
        pad_b = int(bh * 0.42)

        cbx1 = max(0, bx - pad_l)
        cby1 = max(0, by - pad_t)
        cbx2 = min(sub_w, bx + bw + pad_r)
        cby2 = min(sub_h, by + bh + pad_b)

        # Global coordinates in scaled image
        gx1 = sx1 + cbx1
        gy1 = sy1 + cby1
        gx2 = sx1 + cbx2
        gy2 = sy1 + cby2

        # Normalized coordinates [0.0, 1.0]
        norm_x1 = max(0.0, min(1.0, float(gx1) / float(w)))
        norm_y1 = max(0.0, min(1.0, float(gy1) / float(h)))
        norm_x2 = max(0.0, min(1.0, float(gx2) / float(w)))
        norm_y2 = max(0.0, min(1.0, float(gy2) / float(h)))

        return [{
            "bbox": (norm_x1, norm_y1, norm_x2, norm_y2),
            "confidence": 0.88,
            "label": "chart",
        }]
