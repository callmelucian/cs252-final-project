"""
Abstract base class and default implementation for Module 4: Figure & Chart Detector / De-Renderer.
Includes DefaultFigureDetector (mock baseline) and PPStructureV3FigureDetector (production).
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional, Union
import numpy as np

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import FigureRecord, FigureType

logger = logging.getLogger(__name__)

MOCK_FIGURES_PER_INDEX = {
    1: [],
    2: [
        FigureRecord(
            type=FigureType.DIAGRAM,
            bbox=[0.10, 0.40, 0.90, 0.85],
            confidence=0.95,
            dominant_colors=["#1A2B3C", "#4A90E2"],
            table_data=None,
        )
    ],
    3: [
        FigureRecord(
            type=FigureType.CHART,
            bbox=[0.15, 0.35, 0.85, 0.80],
            confidence=0.92,
            dominant_colors=["#E74C3C", "#3498DB"],
            table_data="| Model | Top-5 Error |\n|---|---|\n| AlexNet | 16.4% |\n| VGG-16 | 7.3% |\n| VGG-19 | 7.1% |",
        )
    ],
    4: [
        FigureRecord(
            type=FigureType.DIAGRAM,
            bbox=[0.12, 0.38, 0.88, 0.82],
            confidence=0.91,
            dominant_colors=["#2ECC71", "#F1C40F"],
            table_data=None,
        )
    ],
    5: [
        FigureRecord(
            type=FigureType.CHART,
            bbox=[0.10, 0.35, 0.90, 0.85],
            confidence=0.96,
            dominant_colors=["#9B59B6", "#34495E"],
            table_data="| Depth | ResNet Error |\n|---|---|\n| 18 | 5.71% |\n| 34 | 5.03% |\n| 152 | 3.57% |",
        )
    ],
}


class BaseFigureDetector(BasePipelineStage, ABC):
    """Contract: keyframe_image -> List[FigureRecord]."""

    @property
    def name(self) -> str:
        return "figure_detector"

    @abstractmethod
    async def process(
        self,
        keyframe_image: Union[str, Path, np.ndarray],
        slide_index: int = 1,
    ) -> List[FigureRecord]:
        pass


class DefaultFigureDetector(BaseFigureDetector):
    """
    Default graphical figure & chart detector (mock baseline).
    Teammates can swap this with ChartGemma / LayoutLM / PPStructureV3.
    """

    async def process(
        self,
        keyframe_image: Union[str, Path, np.ndarray],
        slide_index: int = 1,
    ) -> List[FigureRecord]:
        return MOCK_FIGURES_PER_INDEX.get(slide_index, [])


class PPStructureV3FigureDetector(BaseFigureDetector):
    """
    Production layout & figure detector leveraging PP-StructureV3.
    Reuses the shared model singleton and inference cache from PPStructureV3OCREngine
    to extract chart, diagram, and table regions with 0 duplicate inference latency.
    """

    def __init__(
        self,
        formula_model: Optional[str] = None,
        device: Optional[str] = None,
    ) -> None:
        self.formula_model = formula_model
        self.device = device

    async def process(
        self,
        keyframe_image: Union[str, Path, np.ndarray],
        slide_index: int = 1,
        cpu_threads: Optional[int] = None,
    ) -> List[FigureRecord]:
        from app.pipeline.ingestion.ocr import _PPStructureV3Singleton

        result = _PPStructureV3Singleton.process_keyframe(
            image=keyframe_image,
            formula_model=self.formula_model,
            device=self.device,
            cpu_threads=cpu_threads,
        )
        return result.get("figures", [])
