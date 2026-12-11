"""SmolVLM-500M lightweight visual cue and chart classification engine."""

from __future__ import annotations

import logging
from typing import Optional
from PIL import Image

from ..base import BaseExtractor
from ..prompt_builder import build_vlm_prompt
from ..json_cleaner import parse_and_repair_json
from chart_processor.schemas.chart_data import ChartData
from chart_processor.core.memory import clear_cuda_cache

logger = logging.getLogger(__name__)


class SmolVLMExtractor(BaseExtractor):
    """Ultra-fast Vision-Language Model extractor using SmolVLM-500M."""

    def __init__(
        self,
        model_id: str = "HuggingFaceTB/SmolVLM-500M-Instruct",
        device: str = "cuda",
        system_prompt: Optional[str] = None,
        offline_mode: bool = False,
    ):
        self.model_id = model_id
        self.device = device
        self.system_prompt = system_prompt or build_vlm_prompt()
        self.offline_mode = offline_mode
        self._model = None
        self._processor = None
        self._load_attempted = False

    def _load_engine(self):
        if self._model is not None or self.offline_mode or self._load_attempted:
            return
        self._load_attempted = True

        try:
            import torch
            from transformers import AutoModelForImageTextToText, AutoProcessor

            try:
                self._processor = AutoProcessor.from_pretrained(self.model_id, local_files_only=True)
            except Exception:
                logger.info(f"SmolVLM '{self.model_id}' not found locally; operating in fallback mode.")
                return
            self._model = AutoModelForImageTextToText.from_pretrained(
                self.model_id,
                torch_dtype=torch.float16 if self.device == "cuda" else torch.float32,
                device_map="auto" if self.device == "cuda" else None,
            )
            logger.info("SmolVLM engine successfully initialized.")
        except Exception as e:
            logger.warning(f"Could not load SmolVLM '{self.model_id}': {e}. Operating in fallback mode.")
            self._model = None
            self._processor = None

    def extract_chart_data(
        self,
        crop_image: Image.Image,
        figure_id: str = "fig_01",
    ) -> ChartData:
        """Extract visual cues and chart category using SmolVLM."""
        self._load_engine()

        if self._model is not None and self._processor is not None:
            raw_output = self._generate_response(crop_image)
        else:
            self.require_mock_allowed(self.model_id)
            raw_output = """
            {
              "figure_type": "diagram",
              "title": "Slide Diagram",
              "visual_cues": {"color_palette": ["blue", "white"], "shapes": ["curve"]},
              "semantic_summary": "Extracted visual elements from slide."
            }
            """

        parsed_dict = parse_and_repair_json(raw_output)
        clear_cuda_cache()

        try:
            return ChartData(**parsed_dict)
        except Exception:
            return ChartData(
                figure_type=parsed_dict.get("figure_type", "diagram"),
                title=parsed_dict.get("title"),
                semantic_summary=parsed_dict.get("semantic_summary", "Extracted diagram."),
            )

    def _generate_response(self, crop_image: Image.Image) -> str:
        """Forward pass for SmolVLM."""
        import torch

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image"},
                    {"type": "text", "text": self.system_prompt},
                ],
            }
        ]
        prompt = self._processor.apply_chat_template(messages, add_generation_prompt=True)
        inputs = self._processor(text=prompt, images=[crop_image], return_tensors="pt")
        if torch.cuda.is_available() and self.device == "cuda":
            inputs = inputs.to("cuda")

        with torch.no_grad():
            generated_ids = self._model.generate(**inputs, max_new_tokens=256)

        return self._processor.batch_decode(
            generated_ids, skip_special_tokens=True
        )[0]
