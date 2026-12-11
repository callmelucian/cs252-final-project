"""TinyCLIP-ViT-40M CPU chart subtype classifier with CV geometry tie-breaking."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple
from PIL import Image

from chart_processor.schemas.detection import FigureType

logger = logging.getLogger(__name__)

_SUBTYPE_PROMPTS: List[Tuple[FigureType, str]] = [
    (FigureType.BAR_CHART, "a vertical or horizontal bar chart with rectangular bars"),
    (FigureType.LINE_PLOT, "a line plot, step plot, or mathematical curve graph"),
    (FigureType.SCATTER_PLOT, "a 2D coordinate scatter plot with data points"),
    (FigureType.PIE_CHART, "a circular pie chart or donut chart"),
    (FigureType.TABLE, "a data table with rows and columns"),
    (FigureType.DIAGRAM, "a conceptual diagram, flowchart, or geometry proof"),
    (FigureType.EQUATION, "a mathematical formula or equation without plotted axes"),
]


class TinyCLIPSubtypeClassifier:
    """Lightweight CPU zero-shot chart subtype classifier built on TinyCLIP-ViT-40M."""

    def __init__(
        self,
        model_id: str = "wkcn/TinyCLIP-ViT-40M-32-Text-19M-LAION400M",
        device: str = "cpu",
        offline_mode: bool = False,
        clip_model: Optional[Any] = None,
        clip_processor: Optional[Any] = None,
    ) -> None:
        self.model_id = model_id
        self.device = device
        self.offline_mode = offline_mode
        self._model = clip_model
        self._proc = clip_processor
        self._text_embeds = None
        self._load_attempted = False

    def _load(self) -> None:
        if self._text_embeds is not None:
            return
        if self._model is None and (self.offline_mode or self._load_attempted):
            return
        self._load_attempted = True

        try:
            import torch
            from transformers import CLIPModel, CLIPProcessor

            if self._model is None or self._proc is None:
                try:
                    self._proc = CLIPProcessor.from_pretrained(self.model_id, local_files_only=True)
                    self._model = CLIPModel.from_pretrained(self.model_id, local_files_only=True)
                except Exception:
                    if self.offline_mode:
                        return
                    self._proc = CLIPProcessor.from_pretrained(self.model_id)
                    self._model = CLIPModel.from_pretrained(self.model_id)

            if self.device == "cuda" and torch.cuda.is_available():
                self._model = self._model.to("cuda")
            else:
                self.device = "cpu"
            self._model.eval()

            prompts = [p for _, p in _SUBTYPE_PROMPTS]
            t_in = self._proc(text=prompts, return_tensors="pt", padding=True)
            if self.device == "cuda":
                t_in = {k: v.to("cuda") for k, v in t_in.items()}
            with torch.inference_mode():
                t_out = self._model.text_model(
                    input_ids=t_in["input_ids"],
                    attention_mask=t_in["attention_mask"],
                )
                te = self._model.text_projection(t_out.pooler_output)
                self._text_embeds = te / te.norm(dim=-1, keepdim=True)
        except Exception as exc:
            logger.warning(f"TinyCLIP subtype classifier fallback (offline/unavailable): {exc}")
            self._model = None
            self._proc = None
            self._text_embeds = None

    def classify(
        self,
        pil_rgb: Image.Image,
        cv_cues: Optional[Dict[str, Any]] = None,
    ) -> Tuple[FigureType, float, Dict[str, float]]:
        """Return (figure_type, top_probability, score_map)."""
        self._load()
        if self._model is None or self._proc is None or self._text_embeds is None:
            # Fast heuristic fallback using CV structure
            if cv_cues and cv_cues.get("has_bars"):
                return FigureType.BAR_CHART, 0.70, {"bar_chart": 0.70}
            if cv_cues and cv_cues.get("plot_box") is not None:
                return FigureType.LINE_PLOT, 0.65, {"line_plot": 0.65}
            return FigureType.DIAGRAM, 0.50, {"diagram": 0.50}

        import torch

        i_in = self._proc(images=pil_rgb.convert("RGB"), return_tensors="pt")
        if self.device == "cuda":
            i_in = {k: v.to("cuda") for k, v in i_in.items()}
        with torch.inference_mode():
            v_out = self._model.vision_model(pixel_values=i_in["pixel_values"])
            ie = self._model.visual_projection(v_out.pooler_output)
            ie = ie / ie.norm(dim=-1, keepdim=True)
            probs = ((ie @ self._text_embeds.T) * self._model.logit_scale.exp()).softmax(dim=-1)[0].tolist()

        score_map = {ft.value: float(prob) for (ft, _), prob in zip(_SUBTYPE_PROMPTS, probs)}
        best_idx = max(range(len(probs)), key=lambda idx: probs[idx])
        best_type = _SUBTYPE_PROMPTS[best_idx][0]
        best_prob = float(probs[best_idx])

        # Correct arrow-overlaid bar charts (e.g. imo_067621 / imo_076141) using CV filled-bar cues
        if cv_cues and cv_cues.get("has_bars") and best_type == FigureType.LINE_PLOT:
            bar_prob = score_map.get(FigureType.BAR_CHART.value, 0.0)
            if bar_prob >= 0.15 or int(cv_cues.get("bar_count", 0)) >= 4:
                best_type = FigureType.BAR_CHART
                best_prob = max(best_prob, bar_prob)

        return best_type, best_prob, score_map
