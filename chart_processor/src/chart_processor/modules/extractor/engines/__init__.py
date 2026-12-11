"""Extraction backends for multimodal and native CPU chart parsing."""

from __future__ import annotations

from typing import Any, Optional

from ..base import BaseExtractor
from .qwen_vl import QwenVLExtractor
from .smol_vlm import SmolVLMExtractor
from .deplot import DePlotExtractor
from .native_ocr import NativeOCRExtractor


def create_extractor(
    extractor_model: str = "native-ocr",
    device: str = "cpu",
    quantization: str = "4bit",
    offline_mode: bool = False,
    clip_model: Optional[Any] = None,
    clip_processor: Optional[Any] = None,
) -> BaseExtractor:
    """Factory returning a BaseExtractor backend from config name.

    Supported `extractor_model` values:
      - 'native-ocr', 'native', 'rapidocr': Standalone OpenCV + TinyCLIP + RapidOCR CPU extractor.
      - 'native-winocr', 'winocr': Standalone OpenCV + TinyCLIP + Windows OCR CPU extractor.
      - 'native-onnxtr', 'onnxtr': Standalone OpenCV + TinyCLIP + OnnxTR CPU extractor.
      - 'smol-vlm': SmolVLM-500M-Instruct VLM extractor.
      - 'deplot': Google DePlot Pix2Struct extractor.
      - 'qwen2-vl': Qwen2-VL-2B-Instruct VLM extractor.
    """
    key = extractor_model.strip().lower()
    if key in ("native-ocr", "native", "rapidocr"):
        return NativeOCRExtractor(
            ocr_engine="rapidocr",
            device=device,
            offline_mode=offline_mode,
            clip_model=clip_model,
            clip_processor=clip_processor,
        )
    if key in ("native-winocr", "winocr"):
        return NativeOCRExtractor(
            ocr_engine="winocr",
            device=device,
            offline_mode=offline_mode,
            clip_model=clip_model,
            clip_processor=clip_processor,
        )
    if key in ("native-onnxtr", "onnxtr"):
        return NativeOCRExtractor(
            ocr_engine="onnxtr",
            device=device,
            offline_mode=offline_mode,
            clip_model=clip_model,
            clip_processor=clip_processor,
        )
    if key == "smol-vlm":
        return SmolVLMExtractor(device=device, offline_mode=offline_mode)
    if key == "deplot":
        return DePlotExtractor(device=device)
    return QwenVLExtractor(
        device=device,
        quantization=quantization,
        offline_mode=offline_mode,
    )


__all__ = [
    "QwenVLExtractor",
    "SmolVLMExtractor",
    "DePlotExtractor",
    "NativeOCRExtractor",
    "create_extractor",
]
