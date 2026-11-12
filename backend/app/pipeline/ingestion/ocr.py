"""
Abstract base class and default implementation for Module 3: OCR & Formula Engine.
"""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Union, List
import numpy as np

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import OCRResultRecord, OCRBlockRecord


MOCK_OCR_PER_INDEX = {
    1: {
        "full_text": "Introduction & Course Overview: Convolutional Neural Networks, Deep Learning Architectures",
        "blocks": [
            OCRBlockRecord(text="Introduction & Course Overview", bbox=[0.05, 0.08, 0.70, 0.15], confidence=0.98),
            OCRBlockRecord(text="Convolutional Neural Networks", bbox=[0.05, 0.20, 0.65, 0.26], confidence=0.97),
            OCRBlockRecord(text="Deep Learning Architectures", bbox=[0.05, 0.28, 0.60, 0.34], confidence=0.95),
        ],
    },
    2: {
        "full_text": "AlexNet Architecture: 8 layers, ReLU activation, Dropout regularization, GPU acceleration",
        "blocks": [
            OCRBlockRecord(text="AlexNet Architecture", bbox=[0.05, 0.08, 0.50, 0.15], confidence=0.99),
            OCRBlockRecord(text="8 layers, ReLU activation, Dropout", bbox=[0.05, 0.22, 0.75, 0.28], confidence=0.96),
            OCRBlockRecord(text="GPU acceleration", bbox=[0.05, 0.32, 0.45, 0.38], confidence=0.94),
        ],
    },
    3: {
        "full_text": "VGGNet Comparison: 16 and 19 layers, 3x3 small filters, ILSVRC 2014 runner up",
        "blocks": [
            OCRBlockRecord(text="VGGNet Comparison", bbox=[0.05, 0.08, 0.45, 0.15], confidence=0.98),
            OCRBlockRecord(text="16 and 19 layers, 3x3 small filters", bbox=[0.05, 0.22, 0.80, 0.28], confidence=0.96),
        ],
    },
    4: {
        "full_text": "GoogLeNet Inception Modules: 1x1 convolutions, parallel branches, auxiliary classification heads",
        "blocks": [
            OCRBlockRecord(text="GoogLeNet Inception Modules", bbox=[0.05, 0.08, 0.60, 0.15], confidence=0.97),
            OCRBlockRecord(text="1x1 convolutions, parallel branches", bbox=[0.05, 0.22, 0.75, 0.28], confidence=0.95),
        ],
    },
    5: {
        "full_text": "ResNet Deep Residual Learning: 152 layers, skip connections, identity mappings F(x) + x",
        "blocks": [
            OCRBlockRecord(text="ResNet Deep Residual Learning", bbox=[0.05, 0.08, 0.65, 0.15], confidence=0.98),
            OCRBlockRecord(
                text="F(x) + x identity mappings",
                bbox=[0.05, 0.22, 0.55, 0.28],
                confidence=0.96,
                is_formula=True,
                latex=r"F(x) + x",
            ),
        ],
    },
}


class BaseOCREngine(BasePipelineStage, ABC):
    """Contract: keyframe_image -> OCRResultRecord."""

    @property
    def name(self) -> str:
        return "ocr_engine"

    @abstractmethod
    async def process(
        self,
        keyframe_image: Union[str, Path, np.ndarray],
        slide_index: int = 1,
    ) -> OCRResultRecord:
        pass


class DefaultOCREngine(BaseOCREngine):
    """
    Default OCR & LaTeX formula engine.
    Teammates can swap this with PaddleOCR / PPStructureV3 / EasyOCR.
    """

    async def process(
        self,
        keyframe_image: Union[str, Path, np.ndarray],
        slide_index: int = 1,
    ) -> OCRResultRecord:
        data = MOCK_OCR_PER_INDEX.get(slide_index, MOCK_OCR_PER_INDEX[1])
        return OCRResultRecord(
            full_text=data["full_text"],
            blocks=data["blocks"],
        )
