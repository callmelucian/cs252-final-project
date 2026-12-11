"""Visual and data extraction module for charts and diagrams."""

from .base import BaseExtractor
from .prompt_builder import build_vlm_prompt
from .json_cleaner import clean_markdown_fences, parse_and_repair_json, repair_trailing_commas
from .crop_manager import CropManager
from .engines import (
    QwenVLExtractor,
    SmolVLMExtractor,
    DePlotExtractor,
    NativeOCRExtractor,
    create_extractor,
)

__all__ = [
    "BaseExtractor",
    "build_vlm_prompt",
    "clean_markdown_fences",
    "parse_and_repair_json",
    "repair_trailing_commas",
    "CropManager",
    "QwenVLExtractor",
    "SmolVLMExtractor",
    "DePlotExtractor",
    "NativeOCRExtractor",
    "create_extractor",
]
