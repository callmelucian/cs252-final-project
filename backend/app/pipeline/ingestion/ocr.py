"""
Abstract base class and implementations for Module 3: OCR & Formula Engine.
Includes DefaultOCREngine (mock/baseline) and PPStructureV3OCREngine (production PaddleOCR).
"""
from __future__ import annotations

import logging
import os
import re
import threading
from collections import OrderedDict
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import FigureRecord, FigureType, OCRBlockRecord, OCRResultRecord

logger = logging.getLogger(__name__)

# Matches $$...$$, \[...\], $...$ and \(...\) (display math first)
_MATH_RE = re.compile(
    r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\$(.+?)\$|\\\((.+?)\\\)", re.S
)

LAYOUT_TO_FIGURE_TYPE = {
    "chart": FigureType.CHART,
    "table": FigureType.TABLE,
    "image": FigureType.IMAGE,
    "figure": FigureType.IMAGE,
    "diagram": FigureType.DIAGRAM,
    "flowchart": FigureType.DIAGRAM,
    "equation": FigureType.EQUATION,
    "formula": FigureType.EQUATION,
    "code": FigureType.CODE,
}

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


def split_math_markdown(md: str) -> Tuple[str, List[str]]:
    """
    Split PP-StructureV3 Markdown into plain text and extracted LaTeX formulas.
    Strips HTML tags, table placeholders, and Markdown headers while preserving clean text.
    """
    formulas: List[str] = []

    def _grab(m: re.Match) -> str:
        extracted = next((g for g in m.groups() if g is not None), "")
        cleaned = extracted.strip()
        if cleaned:
            formulas.append(cleaned)
        return " "

    text = _MATH_RE.sub(_grab, md or "")
    text = re.sub(r"<[^>]+>", " ", text)                       # HTML tags
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)  # Markdown headers
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text, formulas


_LATEX_COMMAND_RE = re.compile(r"\\([A-Za-z]+)")
# Layout-only commands that carry no searchable meaning.
_LATEX_LAYOUT_COMMANDS = {
    "left", "right", "big", "bigl", "bigr", "Big", "Bigl", "Bigr", "mathrm", "mathbf", "mathit",
    "mathcal", "mathbb", "boldsymbol", "text", "textrm", "textbf", "operatorname", "displaystyle",
    "begin", "end", "quad", "qquad", "array", "aligned", "hspace", "vspace",
}


def latex_to_search_text(latex: str) -> str:
    """
    Turn a LaTeX formula into plain words for keyword search, keeping symbol names:
    r"\\hat{\\beta}_{1} = \\frac{S_{xy}}{S_{xx}}" -> "hat beta 1 frac S xy S xx".
    """
    words = _LATEX_COMMAND_RE.sub(
        lambda m: " " if m.group(1) in _LATEX_LAYOUT_COMMANDS else f" {m.group(1)} ", latex or ""
    )
    words = re.sub(r"[^\w]+|_", " ", words)
    return " ".join(words.split())


def formula_search_text(formulas: List[str]) -> str:
    """Search words for a slide's formulas (duplicates removed, order kept)."""
    seen: List[str] = []
    for f in formulas:
        f = (f or "").strip()
        if f and f not in seen:
            seen.append(f)
    return " ".join(w for w in (latex_to_search_text(f) for f in seen) if w)


def resolve_ocr_device(requested_device: Optional[str] = None) -> str:
    """
    Resolves computation device for PaddleOCR.
    Defaults to OCR_DEVICE environment variable or 'cuda'.
    Gracefully falls back to 'cpu' if 'gpu'/'cuda' is requested but unavailable.
    """
    dev = (requested_device or os.getenv("OCR_DEVICE", "cuda")).strip().lower()
    if dev in ("gpu", "cuda"):
        try:
            import paddle
            if hasattr(paddle, "device") and paddle.device.is_compiled_with_cuda():
                return "gpu"
            logger.warning("CUDA/GPU requested for OCR but Paddle is not compiled with CUDA. Falling back to CPU.")
            return "cpu"
        except Exception as e:
            logger.warning("Could not verify Paddle CUDA capability (%s). Falling back to CPU.", e)
            return "cpu"
    return "cpu"


class _PPStructureV3Singleton:
    """
    Shared model singleton for PPStructureV3 to avoid duplicate model loading in memory
    and avoid re-running inference on the same keyframe image between OCR and Figure stages.
    """
    _engine: Any = None
    _loaded_formula_model: Optional[str] = None
    _loaded_device: Optional[str] = None
    _loaded_cpu_threads: Optional[int] = None  # None: Paddle's default / unknown
    # Small LRU of parsed results keyed by keyframe. The orchestrator runs OCR and figure
    # detection back to back for each slide, so one entry per in-flight job is enough;
    # a few spare entries keep concurrent ingestion jobs from evicting each other's
    # result between those two calls (which would re-run inference).
    CACHE_SIZE = 8
    _cache: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    # One model + cache are shared by every ingestion job in the process. Paddle
    # predictors are not re-entrant, so two jobs OCR-ing at once take turns here.
    _lock = threading.RLock()

    @classmethod
    def get_engine(cls, formula_model: Optional[str] = None, device: Optional[str] = None,
                   cpu_threads: Optional[int] = None) -> Any:
        with cls._lock:
            return cls._get_engine_locked(formula_model=formula_model, device=device, cpu_threads=cpu_threads)

    @classmethod
    def _get_engine_locked(cls, formula_model: Optional[str] = None, device: Optional[str] = None,
                           cpu_threads: Optional[int] = None) -> Any:
        target_model = (formula_model or os.getenv("OCR_FORMULA_MODEL", "S")).strip().upper()
        target_device = resolve_ocr_device(device)
        # CPU thread count (hardware effort level) is fixed when Paddle creates its predictors,
        # so a different count reloads the pipeline. Unknown (None) never forces a reload.
        target_threads = cpu_threads if (cpu_threads and target_device == "cpu") else None
        threads_changed = (
            target_threads is not None
            and cls._loaded_cpu_threads is not None
            and target_threads != cls._loaded_cpu_threads
        )

        if (
            cls._engine is None
            or cls._loaded_formula_model != target_model
            or cls._loaded_device != target_device
            or threads_changed
        ):
            try:
                from paddleocr import PPStructureV3
            except ImportError as exc:
                raise ImportError(
                    "paddleocr is required for real OCR/Layout processing. "
                    "Install with: pip install paddlepaddle paddleocr>=3.7.0"
                ) from exc

            logger.info(
                "Initializing PPStructureV3 (formula=%s, device=%s, cpu_threads=%s)...",
                target_model, target_device, target_threads or "default",
            )
            thread_kwargs = {"cpu_threads": target_threads} if target_threads else {}
            cls._engine = PPStructureV3(
                text_detection_model_name="PP-OCRv6_small_det",
                text_recognition_model_name="PP-OCRv6_small_rec",
                formula_recognition_model_name=f"PP-FormulaNet_plus-{target_model}",
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                use_seal_recognition=False,
                use_chart_recognition=False,
                device=target_device,
                **thread_kwargs,
            )
            cls._loaded_formula_model = target_model
            cls._loaded_device = target_device
            cls._loaded_cpu_threads = target_threads
            cls._cache.clear()

        return cls._engine

    @classmethod
    def process_keyframe(
        cls,
        image: Union[str, Path, np.ndarray],
        formula_model: Optional[str] = None,
        device: Optional[str] = None,
        cpu_threads: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Executes prediction on a keyframe with caching for identical images across stages.
        Returns a dictionary containing 'full_text', 'blocks', and 'figures'.
        Serialized process-wide (see _lock): concurrent ingestion jobs share this model.
        """
        with cls._lock:
            return cls._process_keyframe_locked(image, formula_model=formula_model, device=device,
                                                cpu_threads=cpu_threads)

    @classmethod
    def _process_keyframe_locked(
        cls,
        image: Union[str, Path, np.ndarray],
        formula_model: Optional[str] = None,
        device: Optional[str] = None,
        cpu_threads: Optional[int] = None,
    ) -> Dict[str, Any]:
        if isinstance(image, (str, Path)):
            resolved = Path(image).resolve()
            try:
                mtime = resolved.stat().st_mtime_ns  # a rewritten keyframe is a new entry
            except OSError:
                mtime = 0
            cache_key = f"{resolved}|{mtime}"
        elif isinstance(image, np.ndarray):
            cache_key = f"ndarray_{id(image)}_{image.shape}"
        else:
            cache_key = str(image)

        cached = cls._cache.get(cache_key)
        if cached is not None:
            cls._cache.move_to_end(cache_key)
            return cached

        engine = cls.get_engine(formula_model=formula_model, device=device, cpu_threads=cpu_threads)

        width, height = 1920, 1080
        if isinstance(image, np.ndarray):
            height, width = image.shape[:2]
        elif isinstance(image, (str, Path)) and Path(image).exists():
            try:
                from PIL import Image as PILImage
                with PILImage.open(image) as im:
                    width, height = im.size
            except Exception:
                pass

        img_input = str(image) if isinstance(image, (str, Path)) else image
        raw_res = engine.predict(img_input)[0]

        raw_md = getattr(raw_res, "markdown", "")
        if isinstance(raw_md, dict):
            raw_md = raw_md.get("markdown_texts", "")
        full_text, formulas = split_math_markdown(str(raw_md or ""))

        blocks: List[OCRBlockRecord] = []
        figures: List[FigureRecord] = []

        res_dict = getattr(raw_res, "json", {})
        if isinstance(res_dict, dict):
            layout_data = res_dict.get("res") or res_dict
            boxes = (
                layout_data.get("boxes")
                or layout_data.get("layout_dets")
                or layout_data.get("parsing_res")
            )
            if isinstance(boxes, list):
                for item in boxes:
                    if not isinstance(item, dict):
                        continue
                    label = str(item.get("label") or item.get("category_name", "text")).lower()
                    score = float(item.get("score") or item.get("confidence", 1.0))
                    score = max(0.0, min(1.0, score))

                    coord = item.get("coordinate") or item.get("bbox") or item.get("box")
                    if isinstance(coord, (list, tuple)) and len(coord) == 4:
                        x1 = max(0.0, min(1.0, float(coord[0]) / max(1, width)))
                        y1 = max(0.0, min(1.0, float(coord[1]) / max(1, height)))
                        x2 = max(0.0, min(1.0, float(coord[2]) / max(1, width)))
                        y2 = max(0.0, min(1.0, float(coord[3]) / max(1, height)))
                        norm_bbox = [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]
                    else:
                        norm_bbox = [0.0, 0.0, 1.0, 1.0]

                    if label in ("chart", "table", "image", "figure", "diagram", "flowchart"):
                        fig_type = LAYOUT_TO_FIGURE_TYPE.get(label, FigureType.OTHER)
                        figures.append(
                            FigureRecord(
                                type=fig_type,
                                bbox=norm_bbox,
                                confidence=score,
                                dominant_colors=[],
                                table_data=None,
                            )
                        )
                    else:
                        is_formula = label in ("formula", "equation")
                        txt = str(item.get("text") or item.get("transcription") or "").strip()
                        if txt:
                            blocks.append(
                                OCRBlockRecord(
                                    text=txt,
                                    bbox=norm_bbox,
                                    confidence=score,
                                    is_formula=is_formula,
                                    latex=txt if is_formula else None,
                                )
                            )

        # Fallback to page-level blocks if per-line layout boxes were absent
        if not blocks:
            if full_text:
                blocks.append(
                    OCRBlockRecord(
                        text=full_text,
                        bbox=[0.0, 0.0, 1.0, 1.0],
                        confidence=1.0,
                        is_formula=False,
                    )
                )
            for f in formulas:
                blocks.append(
                    OCRBlockRecord(
                        text=f,
                        bbox=[0.0, 0.0, 1.0, 1.0],
                        confidence=1.0,
                        is_formula=True,
                        latex=f,
                    )
                )

        parsed_output = {
            "full_text": full_text,
            "formulas": formulas,
            "blocks": blocks,
            "figures": figures,
            "markdown": str(raw_md or ""),
        }
        cls._cache[cache_key] = parsed_output
        cls._cache.move_to_end(cache_key)
        while len(cls._cache) > cls.CACHE_SIZE:
            cls._cache.popitem(last=False)
        return parsed_output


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
    Default OCR & LaTeX formula engine (mock baseline).
    Teammates can swap this with PPStructureV3OCREngine (USE_REAL_OCR=1).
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


class PPStructureV3OCREngine(BaseOCREngine):
    """
    Production OCR & LaTeX formula recognition engine powered by PaddleOCR PP-StructureV3.
    Shares model instance and cached inferences with PPStructureV3FigureDetector.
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
    ) -> OCRResultRecord:
        result = _PPStructureV3Singleton.process_keyframe(
            image=keyframe_image,
            formula_model=self.formula_model,
            device=self.device,
            cpu_threads=cpu_threads,
        )
        return OCRResultRecord(
            full_text=result["full_text"],
            blocks=result["blocks"],
        )
