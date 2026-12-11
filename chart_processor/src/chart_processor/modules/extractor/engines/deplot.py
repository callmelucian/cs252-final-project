"""Google DePlot Pix2Struct engine for direct tabular de-rendering."""

from __future__ import annotations

import logging
from typing import Optional
from PIL import Image

from ..base import BaseExtractor
from chart_processor.schemas.chart_data import ChartData, DataSeries, FigureType
from chart_processor.core.memory import clear_cuda_cache

logger = logging.getLogger(__name__)


class DePlotExtractor(BaseExtractor):
    """Direct visual-to-table de-rendering using Google DePlot (282M)."""

    def __init__(
        self,
        model_id: str = "google/deplot",
        device: str = "cuda",
        offline_mode: bool = False,
    ):
        self.model_id = model_id
        self.device = device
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
            from transformers import Pix2StructForConditionalGeneration, Pix2StructProcessor

            logger.info(f"Loading DePlot model '{self.model_id}'...")
            self._processor = Pix2StructProcessor.from_pretrained(self.model_id)
            self._model = Pix2StructForConditionalGeneration.from_pretrained(
                self.model_id,
                torch_dtype=torch.float16 if self.device == "cuda" else torch.float32,
                device_map="auto" if self.device == "cuda" else None,
            )
            logger.info("DePlot engine initialized.")
        except Exception as e:
            logger.warning(f"Could not load DePlot '{self.model_id}': {e}. Operating in fallback mode.")
            self._model = None
            self._processor = None

    def extract_chart_data(
        self,
        crop_image: Image.Image,
        figure_id: str = "fig_01",
    ) -> ChartData:
        """De-render chart into markdown table and structured ChartData."""
        self._load_engine()

        if self._model is not None and self._processor is not None:
            md_table = self._generate_table(crop_image)
        else:
            self.require_mock_allowed(self.model_id)
            md_table = "| Model | Accuracy (%) |\n|---|---|\n| Model A | 75.0 |\n| Model B | 88.5 |\n| Model C | 92.3 |"

        clear_cuda_cache()

        # Parse markdown rows into DataSeries
        series = self._parse_markdown_table(md_table)

        return ChartData(
            figure_type=FigureType.BAR_CHART,
            title="DePlot Extracted Table",
            data_series=series,
            raw_markdown_table=md_table,
            semantic_summary="Tabular data de-rendered directly from visual chart via DePlot.",
        )

    def _generate_table(self, crop_image: Image.Image) -> str:
        """Execute DePlot forward pass."""
        import torch

        inputs = self._processor(images=crop_image, text="Generate underlying data table of the figure:", return_tensors="pt")
        if torch.cuda.is_available() and self.device == "cuda":
            inputs = inputs.to("cuda")

        with torch.no_grad():
            predictions = self._model.generate(**inputs, max_new_tokens=512)

        return self._processor.decode(predictions[0], skip_special_tokens=True)

    def _parse_markdown_table(self, md_table: str) -> list[DataSeries]:
        """Simple parser converting markdown rows into DataSeries."""
        lines = [line.strip() for line in md_table.split("\n") if line.strip() and not line.startswith("|-")]
        if len(lines) < 2:
            return [DataSeries(name="Values", values=[md_table])]

        headers = [h.strip() for h in lines[0].split("|") if h.strip()]
        rows = []
        for line in lines[1:]:
            cells = [c.strip() for c in line.split("|") if c.strip()]
            if cells:
                rows.append(cells)

        series_list = []
        for col_idx, col_name in enumerate(headers):
            col_vals = [r[col_idx] for r in rows if col_idx < len(r)]
            series_list.append(DataSeries(name=col_name, values=col_vals))

        return series_list
