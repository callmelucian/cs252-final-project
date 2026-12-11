"""Segment-level semantic chart verifier ("the last module" false-positive gate).

Runs zero-shot SigLIP-2 Base once per merged candidate segment crop on CPU to reject
non-chart false positives (geometric/tiling proofs, matrices, equations, logos, persons)
so that downstream extraction outputs nothing for false positives.
"""

from __future__ import annotations

import logging
from typing import Tuple
from PIL import Image

logger = logging.getLogger(__name__)

VERIFIER_PROMPTS = [
    "This is a statistical data chart or mathematical function plot with plotted curves or bars.",
    "This is a geometric proof diagram, tiling puzzle grid, crossword grid, or vector transformation arrows.",
    "This is a mathematical formula, matrix equation, or plain text slide.",
    "This is a photo of a person, speaker, or logo.",
]
VERIFIER_LABELS = ["chart", "diagram", "equation_or_text", "person_or_logo"]


class SigLIP2SegmentVerifier:
    """Zero-shot segment-level verifier using google/siglip2-base-patch16-224."""

    def __init__(
        self,
        model_id: str = "google/siglip2-base-patch16-224",
        device: str = "cpu",
        min_chart_prob: float = 0.45,
        offline_mode: bool = False,
    ):
        self.model_id = model_id
        self.device = device
        self.min_chart_prob = min_chart_prob
        self.offline_mode = offline_mode
        self._processor = None
        self._model = None
        self._text_embeds = None
        self._load_attempted = False

    def _load_model(self) -> None:
        if self._model is not None or self.offline_mode or self._load_attempted:
            return
        self._load_attempted = True
        try:
            import torch
            from transformers import AutoModel, AutoProcessor

            try:
                self._processor = AutoProcessor.from_pretrained(self.model_id, local_files_only=True)
                self._model = AutoModel.from_pretrained(self.model_id, local_files_only=True)
            except Exception:
                logger.info(f"Downloading '{self.model_id}' for segment verification...")
                self._processor = AutoProcessor.from_pretrained(self.model_id)
                self._model = AutoModel.from_pretrained(self.model_id)

            if self.device == "cuda" and torch.cuda.is_available():
                self._model = self._model.to("cuda")
            else:
                self.device = "cpu"
            self._model.eval()

            # Pre-compute normalized text features once
            t_in = self._processor(
                text=VERIFIER_PROMPTS,
                padding="max_length",
                max_length=64,
                return_tensors="pt",
            )
            if self.device == "cuda":
                t_in = {k: v.to("cuda") for k, v in t_in.items()}
            with torch.inference_mode():
                te = self._model.get_text_features(**t_in)
                if hasattr(te, "pooler_output"):
                    te = te.pooler_output
                self._text_embeds = te / te.norm(dim=-1, keepdim=True)
            logger.info(f"Loaded SigLIP2SegmentVerifier '{self.model_id}' on device={self.device}")
        except Exception as e:
            logger.warning(f"Could not load SigLIP2SegmentVerifier '{self.model_id}': {e}; bypassing verifier.")
            self._model = None
            self._processor = None

    def verify_crop(self, crop_image: Image.Image) -> Tuple[bool, str, float]:
        """Return (is_chart, predicted_label, chart_probability) for a candidate crop."""
        self._load_model()
        if self._model is None or self._processor is None or self._text_embeds is None:
            return True, "chart", 1.0

        import torch

        i_in = self._processor(images=crop_image.convert("RGB"), return_tensors="pt")
        if self.device == "cuda":
            i_in = {k: v.to("cuda") for k, v in i_in.items()}

        with torch.inference_mode():
            ie = self._model.get_image_features(**i_in)
            if hasattr(ie, "pooler_output"):
                ie = ie.pooler_output
            ie = ie / ie.norm(dim=-1, keepdim=True)
            logits = (ie @ self._text_embeds.T) * self._model.logit_scale.exp() + self._model.logit_bias
            probs = logits.softmax(dim=-1)[0].cpu().tolist()

        top_idx = int(max(range(len(probs)), key=lambda i: probs[i]))
        chart_prob = float(probs[0])
        pred_label = VERIFIER_LABELS[top_idx]
        is_chart = (top_idx == 0) and (chart_prob >= self.min_chart_prob)
        return is_chart, pred_label, chart_prob
