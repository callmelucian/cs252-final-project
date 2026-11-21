"""Crop management and pixel bounding utilities for VLM extraction."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Tuple, Union, Optional
import numpy as np
from PIL import Image

from chart_processor.core.image_ops import prepare_chart_crop

logger = logging.getLogger(__name__)


class CropManager:
    """Manages high-resolution cropping, pixel bounding, and crop disk storage."""

    def __init__(
        self,
        max_pixels: int = 589824,
        save_crops: bool = True,
        output_crops_dir: Optional[str | Path] = None,
    ):
        self.max_pixels = max_pixels
        self.save_crops = save_crops
        self.output_crops_dir = Path(output_crops_dir) if output_crops_dir else Path("./output/cropped_figures")
        if self.save_crops:
            self.output_crops_dir.mkdir(parents=True, exist_ok=True)

    def extract_crop(
        self,
        raw_frame: Union[np.ndarray, Image.Image],
        bbox: Tuple[float, float, float, float],
        figure_id: str = "fig_01",
    ) -> Image.Image:
        """Extract a bounded crop from the original uncompressed frame in RAM."""
        crop_pil = prepare_chart_crop(raw_frame, bbox, max_pixels=self.max_pixels)

        if self.save_crops:
            out_path = self.output_crops_dir / f"{figure_id}.png"
            try:
                crop_pil.save(out_path, format="PNG")
                logger.debug(f"Saved figure crop to {out_path}")
            except Exception as e:
                logger.warning(f"Could not save crop image to {out_path}: {e}")

        return crop_pil
