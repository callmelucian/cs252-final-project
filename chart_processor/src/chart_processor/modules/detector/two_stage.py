"""Strategy 2: Two-stage detector (Fast Region Proposal + TinyCLIP Chart Verifier)."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import cv2
import numpy as np
from PIL import Image

from .base import BaseDetector
from .preprocessor import preprocess_for_detection
from .postprocessor import create_slide_layout_result
from chart_processor.schemas.detection import SlideLayoutResult

logger = logging.getLogger(__name__)

DEFAULT_PROMPTS = [
    "a data chart or function graph such as a bar chart, line plot, curve graph, or pie chart",
    "a geometric diagram, vector arrows on a grid, linear transformation parallelogram, puzzle grid, crossword grid, square tiling, or flowchart",
    "a mathematical equation, matrix algebra, or handwritten formula",
    "a person or speaker talking",
    "plain text slide or title screen",
    "a website graphic or logo icon",
]


def _default_doclaynet_path() -> str:
    pkg_models = Path(__file__).resolve().parents[4] / "models" / "yolov8n_doclaynet.pt"
    if pkg_models.exists():
        return str(pkg_models)
    return "yolov8n_doclaynet.pt"


def _box_iou(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    area_a = max(1e-6, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1e-6, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / (area_a + area_b - inter)


class TwoStageChartDetector(BaseDetector):
    """Two-stage chart detector designed for high FPS on CPU and GPU.

    Stage 1 (Proposal):
      - Runs yolov8n_doclaynet.pt to propose Picture / Table boxes (excluding Formula/Text).
      - If no DocLayNet Picture/Table is found, checks COCO yolov8n.pt for tv/monitor screens
        (classroom recordings) and person regions, falling back to full-frame candidacy for
        full-screen dark-mode animations.
    Stage 2 (Verification):
      - Runs TinyCLIP (with cached text embeddings) in a single batch across candidate crops,
        accepting crops classified as charts/plots above `chart_prob_threshold`.
    """

    def __init__(
        self,
        doclaynet_model_path: Optional[str] = None,
        coco_model_path: str = "yolov8n.pt",
        clip_model_id: str = "wkcn/TinyCLIP-ViT-40M-32-Text-19M-LAION400M",
        device: str = "cpu",
        proposal_conf: float = 0.25,
        chart_prob_threshold: float = 0.35,
        max_detection_size: int = 640,
        target_classes: Optional[List[str]] = None,
    ):
        self.doclaynet_model_path = doclaynet_model_path or _default_doclaynet_path()
        self.coco_model_path = coco_model_path
        self.clip_model_id = clip_model_id
        self.device = device
        self.proposal_conf = proposal_conf
        self.chart_prob_threshold = chart_prob_threshold
        self.max_detection_size = max_detection_size
        self.target_classes = target_classes or ["chart", "diagram", "table", "figure"]

        self._doc_yolo = None
        self._coco_yolo = None
        self._clip_proc = None
        self._clip_model = None
        self._text_embeds = None
        self.last_stage1_ms: float = 0.0
        self.last_stage2_ms: float = 0.0

    def _load_model(self):
        if self._clip_model is not None:
            return
        import torch
        from ultralytics import YOLO
        from transformers import CLIPProcessor, CLIPModel

        if Path(self.doclaynet_model_path).exists():
            self._doc_yolo = YOLO(self.doclaynet_model_path)
        else:
            logger.warning(f"DocLayNet weights not found at {self.doclaynet_model_path}; Stage 1 will rely on COCO/full-frame.")

        try:
            self._coco_yolo = YOLO(self.coco_model_path)
        except Exception as e:
            logger.warning(f"Could not load COCO YOLO '{self.coco_model_path}': {e}")

        try:
            self._clip_proc = CLIPProcessor.from_pretrained(self.clip_model_id, local_files_only=True)
            self._clip_model = CLIPModel.from_pretrained(self.clip_model_id, local_files_only=True)
        except Exception:
            logger.info(f"Downloading '{self.clip_model_id}' from HuggingFace Hub...")
            self._clip_proc = CLIPProcessor.from_pretrained(self.clip_model_id)
            self._clip_model = CLIPModel.from_pretrained(self.clip_model_id)

        if self.device == "cuda" and torch.cuda.is_available():
            self._clip_model = self._clip_model.to("cuda")
        else:
            self.device = "cpu"
        self._clip_model.eval()

        # Pre-compute text embeddings once so per-frame verification only runs vision encoder
        text_inputs = self._clip_proc(text=DEFAULT_PROMPTS, return_tensors="pt", padding=True)
        if self.device == "cuda":
            text_inputs = {k: v.to("cuda") for k, v in text_inputs.items()}
        with torch.no_grad():
            text_out = self._clip_model.text_model(
                input_ids=text_inputs["input_ids"],
                attention_mask=text_inputs["attention_mask"],
            )
            te = self._clip_model.text_projection(text_out.pooler_output)
            self._text_embeds = te / te.norm(dim=-1, keepdim=True)

        logger.info(f"Loaded TwoStageChartDetector (TinyCLIP={self.clip_model_id}) on device={self.device}")

    def _propose_candidates(
        self, scaled_bgr: np.ndarray
    ) -> List[Tuple[Tuple[float, float, float, float], str]]:
        """Return list of ((x1, y1, x2, y2) normalized, source_label) candidate crops."""
        sh, sw = scaled_bgr.shape[:2]
        candidates: List[Tuple[Tuple[float, float, float, float], str]] = []
        person_boxes: List[Tuple[float, float, float, float]] = []
        doc_has_only_text_or_formula = False

        if self._doc_yolo is not None:
            res = self._doc_yolo(
                scaled_bgr, conf=self.proposal_conf, device=self.device, verbose=False
            )[0]
            if res.boxes is not None and len(res.boxes) > 0:
                doc_labels = []
                for b, c in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.cls.cpu().numpy()):
                    lbl = str(self._doc_yolo.names.get(int(c), "")).lower()
                    doc_labels.append(lbl)
                    if lbl in ("picture", "table", "figure", "chart"):
                        box = (
                            max(0.0, min(1.0, float(b[0]) / sw)),
                            max(0.0, min(1.0, float(b[1]) / sh)),
                            max(0.0, min(1.0, float(b[2]) / sw)),
                            max(0.0, min(1.0, float(b[3]) / sh)),
                        )
                        if (box[2] - box[0]) * (box[3] - box[1]) > 0.01:
                            candidates.append((box, lbl))
                if not candidates and doc_labels:
                    doc_has_only_text_or_formula = all(
                        l in ("text", "title", "section-header", "list-item", "formula", "caption", "footnote", "page-header", "page-footer")
                        for l in doc_labels
                    )

        # If DocLayNet found no Picture/Table, check COCO for TV/monitor screens or persons
        if not candidates and self._coco_yolo is not None:
            res_c = self._coco_yolo(
                scaled_bgr, conf=0.28, device=self.device, verbose=False
            )[0]
            if res_c.boxes is not None:
                for b, c in zip(res_c.boxes.xyxy.cpu().numpy(), res_c.boxes.cls.cpu().numpy()):
                    lbl = str(self._coco_yolo.names.get(int(c), "")).lower()
                    box = (
                        max(0.0, min(1.0, float(b[0]) / sw)),
                        max(0.0, min(1.0, float(b[1]) / sh)),
                        max(0.0, min(1.0, float(b[2]) / sw)),
                        max(0.0, min(1.0, float(b[3]) / sh)),
                    )
                    if lbl in ("tv", "monitor"):
                        candidates.append((box, "screen"))
                    elif lbl == "person":
                        person_boxes.append(box)

        # Filter candidates heavily overlapping a person box
        if person_boxes and candidates:
            candidates = [
                (box, lbl)
                for box, lbl in candidates
                if max((_box_iou(box, pb) for pb in person_boxes), default=0.0) < 0.55
            ]

        # Full-screen animation fallback: when no sub-box was proposed and frame isn't
        # a speaker shot (no large person)
        if not candidates:
            max_person_area = max(
                ((pb[2] - pb[0]) * (pb[3] - pb[1]) for pb in person_boxes),
                default=0.0,
            )
            if max_person_area < 0.15:
                candidates.append(((0.0, 0.0, 1.0, 1.0), "fullscreen"))

        return candidates

    def detect_layout(
        self,
        frame_bgr: np.ndarray,
        slide_id: str = "slide_001",
    ) -> SlideLayoutResult:
        """Run Stage 1 proposal + Stage 2 TinyCLIP chart verification."""
        import torch

        start_time = time.perf_counter()
        self._load_model()

        scaled_bgr, _ = preprocess_for_detection(frame_bgr, max_size=self.max_detection_size)
        t_s1 = time.perf_counter()
        candidates = self._propose_candidates(scaled_bgr)
        self.last_stage1_ms = (time.perf_counter() - t_s1) * 1000.0
        self.last_stage2_ms = 0.0

        raw_detections: List[Dict[str, Any]] = []
        if candidates:
            orig_h, orig_w = frame_bgr.shape[:2]
            rgb_full = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            crops: List[Image.Image] = []
            valid_candidates: List[Tuple[Tuple[float, float, float, float], str]] = []

            for box, src_lbl in candidates:
                x1 = max(0, int(box[0] * orig_w))
                y1 = max(0, int(box[1] * orig_h))
                x2 = min(orig_w, int(box[2] * orig_w))
                y2 = min(orig_h, int(box[3] * orig_h))
                if x2 - x1 < 24 or y2 - y1 < 24:
                    continue
                crops.append(Image.fromarray(rgb_full[y1:y2, x1:x2]))
                valid_candidates.append((box, src_lbl))

            if crops:
                t_s2 = time.perf_counter()
                img_inputs = self._clip_proc(images=crops, return_tensors="pt")
                if self.device == "cuda":
                    img_inputs = {k: v.to("cuda") for k, v in img_inputs.items()}

                with torch.no_grad():
                    vis_out = self._clip_model.vision_model(pixel_values=img_inputs["pixel_values"])
                    img_embeds = self._clip_model.visual_projection(vis_out.pooler_output)
                    img_embeds = img_embeds / img_embeds.norm(dim=-1, keepdim=True)
                    logits = (img_embeds @ self._text_embeds.T) * self._clip_model.logit_scale.exp()
                    probs_batch = logits.softmax(dim=-1).cpu().tolist()
                self.last_stage2_ms = (time.perf_counter() - t_s2) * 1000.0

                for (box, src_lbl), probs in zip(valid_candidates, probs_batch):
                    top_idx = int(max(range(len(probs)), key=lambda i: probs[i]))
                    top_prob = float(probs[top_idx])
                    # Index 0 = data chart/plot, Index 1 = geometric/puzzle diagram
                    if top_idx == 0 and top_prob >= self.chart_prob_threshold:
                        out_label = "table" if src_lbl == "table" else "chart"
                        raw_detections.append({
                            "bbox": box,
                            "confidence": top_prob,
                            "label": out_label,
                        })
                    elif top_idx == 1 and top_prob >= self.chart_prob_threshold:
                        raw_detections.append({
                            "bbox": box,
                            "confidence": top_prob,
                            "label": "diagram",
                        })

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0
        return create_slide_layout_result(
            slide_id=slide_id,
            raw_detections=raw_detections,
            target_classes=self.target_classes,
            min_confidence=self.chart_prob_threshold,
            processing_time_ms=elapsed_ms,
        )
