"""Strategy 1: PP-DocLayoutV3 chart and layout detector via HuggingFace Transformers."""

from __future__ import annotations

import logging
import time
from typing import List, Dict, Any, Optional
import cv2
import numpy as np
from PIL import Image

from .base import BaseDetector
from .postprocessor import create_slide_layout_result
from chart_processor.schemas.detection import SlideLayoutResult

logger = logging.getLogger(__name__)


class PPDocLayoutDetector(BaseDetector):
    """Layout detector using PaddlePaddle/PP-DocLayoutV3_safetensors.

    Unlike generic document detectors, PP-DocLayoutV3 explicitly distinguishes
    'chart' from 'image', 'formula', 'number', and 'text'.
    """

    def __init__(
        self,
        model_id: str = "PaddlePaddle/PP-DocLayoutV3_safetensors",
        device: str = "cpu",
        conf_threshold: float = 0.35,
        target_classes: Optional[List[str]] = None,
        input_size: Optional[int] = None,
    ):
        self.model_id = model_id
        self.device = device
        self.conf_threshold = conf_threshold
        self.target_classes = target_classes or ["chart", "table"]
        # Use 640x640 on CPU (~2x faster than 800x800 with high accuracy), 800x800 on GPU
        self.input_size = input_size or (800 if device == "cuda" else 640)
        self._processor = None
        self._model = None

    def _load_model(self):
        if self._model is not None:
            return
        import torch
        from transformers import AutoImageProcessor, AutoModelForObjectDetection

        try:
            self._processor = AutoImageProcessor.from_pretrained(self.model_id, local_files_only=True)
            self._model = AutoModelForObjectDetection.from_pretrained(self.model_id, local_files_only=True)
        except Exception:
            logger.info(f"Downloading '{self.model_id}' from HuggingFace Hub...")
            self._processor = AutoImageProcessor.from_pretrained(self.model_id)
            self._model = AutoModelForObjectDetection.from_pretrained(self.model_id)

        if self.device == "cuda" and torch.cuda.is_available():
            self._model = self._model.to("cuda")
        else:
            self.device = "cpu"
        self._model.eval()
        logger.info(f"Loaded PP-DocLayoutV3 '{self.model_id}' on device={self.device}")

    def detect_layout(
        self,
        frame_bgr: np.ndarray,
        slide_id: str = "slide_001",
    ) -> SlideLayoutResult:
        """Detect charts/tables in a BGR frame using PP-DocLayoutV3."""
        import torch

        start_time = time.perf_counter()
        self._load_model()

        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)

        inputs = self._processor(
            images=pil_img,
            size={"height": self.input_size, "width": self.input_size},
            return_tensors="pt",
        )
        if self.device == "cuda":
            inputs = {k: v.to("cuda") for k, v in inputs.items()}

        with torch.inference_mode():
            outputs = self._model(**inputs)

        processed = self._processor.post_process_object_detection(
            outputs,
            target_sizes=[(h, w)],
            threshold=self.conf_threshold,
        )[0]

        raw_detections: List[Dict[str, Any]] = []
        id2label = self._model.config.id2label
        for score, label_id, box in zip(
            processed["scores"], processed["labels"], processed["boxes"]
        ):
            label_name = str(id2label[int(label_id)]).lower()
            bx1, by1, bx2, by2 = box.tolist()
            raw_detections.append({
                "bbox": (
                    max(0.0, min(1.0, bx1 / w)),
                    max(0.0, min(1.0, by1 / h)),
                    max(0.0, min(1.0, bx2 / w)),
                    max(0.0, min(1.0, by2 / h)),
                ),
                "confidence": float(score),
                "label": label_name,
            })

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        return create_slide_layout_result(
            slide_id=slide_id,
            raw_detections=raw_detections,
            target_classes=self.target_classes,
            min_confidence=self.conf_threshold,
            processing_time_ms=elapsed_ms,
        )
