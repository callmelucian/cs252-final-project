"""
Abstract base class and implementations for Module 3: OCR & Formula Engine.
Includes DefaultOCREngine (mock/baseline) and PPStructureV3OCREngine (production PaddleOCR).
"""
from __future__ import annotations

import inspect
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


def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _ocr_max_side() -> int:
    try:
        return max(0, int(os.getenv("OCR_MAX_SIDE", "1280")))
    except ValueError:
        return 1280


def _imread_bgr(path: Union[str, Path]) -> Optional[np.ndarray]:
    """Read an image as BGR. cv2.imread cannot open non-ASCII paths on Windows; imdecode can."""
    try:
        import cv2

        return cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        return None


def _ocr_scale(w: int, h: int, max_side: int) -> float:
    """
    Downscale factor so the image fits max_side x (max_side * 9/16), i.e. 1280 -> 720p
    in either orientation (a 4:3 slide becomes 960x720, as in the OCR benchmark).
    """
    if max_side <= 0 or w <= 0 or h <= 0:
        return 1.0
    return min(1.0, max_side / float(max(w, h)), (max_side * 9 / 16) / float(min(w, h)))


def _prepare_ocr_image(
    image: Union[str, Path, np.ndarray], max_side: int
) -> Tuple[Union[str, np.ndarray], int, int]:
    """
    Load and downscale image in memory so it fits 720p for max_side=1280 (see _ocr_scale).
    Never mutates the keyframe file on disk; falls back cleanly for non-image test dummies.
    """
    if isinstance(image, np.ndarray):
        h, w = image.shape[:2]
        scale = _ocr_scale(w, h, max_side)
        if scale < 1.0:
            import cv2

            nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
            return cv2.resize(image, (nw, nh), interpolation=cv2.INTER_AREA), nw, nh
        return image, w, h

    if isinstance(image, (str, Path)) and Path(image).exists():
        try:
            import cv2

            arr = _imread_bgr(image)
            if arr is not None:
                h, w = arr.shape[:2]
                scale = _ocr_scale(w, h, max_side)
                if scale < 1.0:
                    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
                    return cv2.resize(arr, (nw, nh), interpolation=cv2.INTER_AREA), nw, nh
                return str(image), w, h
        except Exception:
            pass
        try:
            from PIL import Image as PILImage

            with PILImage.open(image) as im:
                w, h = im.size
                return str(image), w, h
        except Exception:
            pass

    return str(image), 1920, 1080


def _norm_bbox(coord: Any, width: int, height: int) -> List[float]:
    """Normalize [x1, y1, x2, y2] or 4-point polygon coordinates into [0.0, 1.0]."""
    if isinstance(coord, (list, tuple)) and len(coord) == 4:
        if all(isinstance(p, (list, tuple)) and len(p) >= 2 for p in coord):
            xs = [float(p[0]) for p in coord]
            ys = [float(p[1]) for p in coord]
            coord = [min(xs), min(ys), max(xs), max(ys)]
        x1 = max(0.0, min(1.0, float(coord[0]) / max(1, width)))
        y1 = max(0.0, min(1.0, float(coord[1]) / max(1, height)))
        x2 = max(0.0, min(1.0, float(coord[2]) / max(1, width)))
        y2 = max(0.0, min(1.0, float(coord[3]) / max(1, height)))
        return [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]
    return [0.0, 0.0, 1.0, 1.0]


def _pixel_rect(coord: Any) -> Optional[Tuple[float, float, float, float]]:
    """Convert [x1, y1, x2, y2] or 4-point polygon coordinates into (x1, y1, x2, y2)."""
    if isinstance(coord, (list, tuple)) and len(coord) == 4:
        if all(isinstance(p, (list, tuple)) and len(p) >= 2 for p in coord):
            xs = [float(p[0]) for p in coord]
            ys = [float(p[1]) for p in coord]
            return (min(xs), min(ys), max(xs), max(ys))
        x1, y1, x2, y2 = (float(coord[0]), float(coord[1]), float(coord[2]), float(coord[3]))
        return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
    return None


def _center_in_rect(inner: Tuple[float, float, float, float], outer: Tuple[float, float, float, float]) -> bool:
    cx = 0.5 * (inner[0] + inner[2])
    cy = 0.5 * (inner[1] + inner[3])
    return outer[0] <= cx <= outer[2] and outer[1] <= cy <= outer[3]


def _html_table_to_text(html: str) -> str:
    """Flatten HTML table markup into readable row-separated plain text."""
    if not html:
        return ""
    txt = re.sub(r"</t[dh]>", " ", html, flags=re.I)
    txt = re.sub(r"</tr>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", txt)
    lines = [" ".join(line.split()) for line in txt.splitlines()]
    return "\n".join(line for line in lines if line)


def _strip_math_delimiters(text: str) -> str:
    t = text.strip()
    for left, right in (("$$", "$$"), (r"\[", r"\]"), ("$", "$"), (r"\(", r"\)")):
        if t.startswith(left) and t.endswith(right) and len(t) > len(left) + len(right):
            return t[len(left) : -len(right)].strip()
    return t


_FIGURE_LABELS = {"chart", "table", "image", "figure", "diagram", "flowchart"}
_FORMULA_LABELS = {"formula", "equation", "display_formula", "inline_formula"}


def _ocr_text_tier(target_device: str) -> str:
    raw = os.getenv("OCR_TEXT_TIER")
    if raw:
        val = raw.strip().lower()
        if val in ("tiny", "small", "medium"):
            return val
    return "tiny" if target_device == "cpu" else "small"


def _ocr_layout_model(target_device: str) -> str:
    raw = os.getenv("OCR_LAYOUT_MODEL")
    if raw and raw.strip():
        return raw.strip()
    # Smaller layout models (-S/-M) miss slide body boxes and merge formulas; keep _plus-L on CPU too.
    return "PP-DocLayout_plus-L"


def _ocr_rec_batch_size() -> int:
    try:
        return max(1, int(os.getenv("OCR_REC_BATCH_SIZE", "6")))
    except ValueError:
        return 6


def _ocr_det_limit_side_len(target_device: str) -> Optional[int]:
    raw = os.getenv("OCR_DET_LIMIT_SIDE_LEN")
    if raw:
        try:
            v = int(raw)
            return v if v > 0 else None
        except ValueError:
            pass
    return 736 if target_device == "cpu" else None


def _ocr_diff_max_ratio() -> float:
    try:
        return max(0.0, min(1.0, float(os.getenv("OCR_DIFF_MAX_RATIO", "0.18"))))
    except ValueError:
        return 0.18


def _build_ppstructure_kwargs(
    cls_or_fn: Any,
    target_model: str,
    target_device: str,
    target_threads: Optional[int],
    text_tier: Optional[str] = None,
    layout_model: Optional[str] = None,
) -> Dict[str, Any]:
    """Build PPStructureV3 init kwargs, filtering optional flags to what the installed signature accepts."""
    tier = text_tier or _ocr_text_tier(target_device)
    layout = layout_model or _ocr_layout_model(target_device)
    kwargs: Dict[str, Any] = {
        "layout_detection_model_name": layout,
        "text_detection_model_name": f"PP-OCRv6_{tier}_det",
        "text_recognition_model_name": f"PP-OCRv6_{tier}_rec",
        "text_recognition_batch_size": _ocr_rec_batch_size(),
        "formula_recognition_model_name": f"PP-FormulaNet_plus-{target_model}",
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
        "use_textline_orientation": False,
        "use_seal_recognition": False,
        "use_chart_recognition": False,
        # Tables only need flat searchable text for timestamp retrieval; skip heavy table structure by default.
        "use_table_recognition": _env_flag("OCR_TABLE_RECOGNITION", False),
        "use_region_detection": _env_flag("OCR_REGION_DETECTION", False),
        "device": target_device,
    }
    det_limit = _ocr_det_limit_side_len(target_device)
    if det_limit is not None:
        kwargs["text_det_limit_side_len"] = det_limit
    if target_threads:
        kwargs["cpu_threads"] = target_threads
    try:
        sig = inspect.signature(cls_or_fn)
        has_varkw = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        if not has_varkw:
            kwargs = {k: v for k, v in kwargs.items() if k in sig.parameters}
    except (TypeError, ValueError):
        pass
    return kwargs


def _parse_ppstructure_result(raw_res: Any, width: int, height: int) -> Dict[str, Any]:
    """
    Parse a PP-StructureV3 prediction object across both mock/legacy flat JSON (`boxes`)
    and PaddleOCR 3.x nested JSON (`layout_det_res`, `parsing_res_list`, `table_res_list`,
    `overall_ocr_res`).
    """
    raw_md = getattr(raw_res, "markdown", "")
    if isinstance(raw_md, dict):
        raw_md = raw_md.get("markdown_texts", "")
    full_text, formulas = split_math_markdown(str(raw_md or ""))

    blocks: List[OCRBlockRecord] = []
    figures: List[FigureRecord] = []

    res_dict = getattr(raw_res, "json", {})
    if isinstance(res_dict, dict):
        layout_data = res_dict.get("res") or res_dict

        # 1. Legacy / flat box list (or mock tests)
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
                score = max(0.0, min(1.0, float(item.get("score") or item.get("confidence", 1.0))))
                norm_bbox = _norm_bbox(item.get("coordinate") or item.get("bbox") or item.get("box"), width, height)

                if label in _FIGURE_LABELS:
                    figures.append(
                        FigureRecord(
                            type=LAYOUT_TO_FIGURE_TYPE.get(label, FigureType.OTHER),
                            bbox=norm_bbox,
                            confidence=score,
                            dominant_colors=[],
                            table_data=None,
                        )
                    )
                else:
                    is_formula = label in _FORMULA_LABELS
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

        # 2. PaddleOCR 3.x layout_det_res -> figures
        layout_det = layout_data.get("layout_det_res")
        det_boxes = layout_det.get("boxes") if isinstance(layout_det, dict) else layout_det
        table_rects: List[Tuple[FigureRecord, Tuple[float, float, float, float]]] = []
        if isinstance(det_boxes, list):
            for item in det_boxes:
                if not isinstance(item, dict):
                    continue
                label = str(item.get("label") or "").lower()
                if label in _FIGURE_LABELS:
                    score = max(0.0, min(1.0, float(item.get("score") or 1.0)))
                    raw_coord = item.get("coordinate") or item.get("bbox")
                    norm_bbox = _norm_bbox(raw_coord, width, height)
                    fig = FigureRecord(
                        type=LAYOUT_TO_FIGURE_TYPE.get(label, FigureType.OTHER),
                        bbox=norm_bbox,
                        confidence=score,
                        dominant_colors=[],
                        table_data=None,
                    )
                    figures.append(fig)
                    if label == "table":
                        rect = _pixel_rect(raw_coord)
                        if rect is not None:
                            table_rects.append((fig, rect))

        # 3. PaddleOCR 3.x parsing_res_list -> text / formula blocks (and figures if layout_det_res absent)
        seen_formula_blocks = {b.latex for b in blocks if b.is_formula and b.latex}
        parsing_list = layout_data.get("parsing_res_list")
        if isinstance(parsing_list, list):
            for item in parsing_list:
                if not isinstance(item, dict):
                    continue
                label = str(item.get("block_label") or item.get("label") or "text").lower()
                score = max(0.0, min(1.0, float(item.get("score") or 1.0)))
                raw_coord = item.get("block_bbox") or item.get("coordinate") or item.get("bbox")
                norm_bbox = _norm_bbox(raw_coord, width, height)
                content = str(item.get("block_content") or item.get("text") or "").strip()

                if label in _FIGURE_LABELS and not det_boxes:
                    fig = FigureRecord(
                        type=LAYOUT_TO_FIGURE_TYPE.get(label, FigureType.OTHER),
                        bbox=norm_bbox,
                        confidence=score,
                        dominant_colors=[],
                        table_data=_html_table_to_text(content) if label == "table" and "<" in content else (content or None),
                    )
                    figures.append(fig)
                    if label == "table" and fig.table_data is None:
                        rect = _pixel_rect(raw_coord)
                        if rect is not None:
                            table_rects.append((fig, rect))
                elif content:
                    is_formula = label in _FORMULA_LABELS
                    if is_formula:
                        cleaned = _strip_math_delimiters(content)
                        if cleaned:
                            if cleaned not in formulas:
                                formulas.append(cleaned)
                            if cleaned not in seen_formula_blocks:
                                seen_formula_blocks.add(cleaned)
                                blocks.append(
                                    OCRBlockRecord(
                                        text=cleaned,
                                        bbox=norm_bbox,
                                        confidence=score,
                                        is_formula=True,
                                        latex=cleaned,
                                    )
                                )
                    else:
                        # PaddleOCR 3.x often keeps inline/display $...$ inside text blocks; extract both.
                        plain_content, inline_fms = split_math_markdown(content)
                        if plain_content:
                            blocks.append(
                                OCRBlockRecord(
                                    text=plain_content,
                                    bbox=norm_bbox,
                                    confidence=score,
                                    is_formula=False,
                                    latex=None,
                                )
                            )
                        for fm in inline_fms:
                            if fm not in formulas:
                                formulas.append(fm)
                            if fm not in seen_formula_blocks:
                                seen_formula_blocks.add(fm)
                                blocks.append(
                                    OCRBlockRecord(
                                        text=fm,
                                        bbox=norm_bbox,
                                        confidence=score,
                                        is_formula=True,
                                        latex=fm,
                                    )
                                )

        # 4. PaddleOCR 3.x table_res_list (populated when OCR_TABLE_RECOGNITION=1)
        table_list = layout_data.get("table_res_list")
        if isinstance(table_list, list):
            extra_table_texts: List[str] = []
            for item in table_list:
                if not isinstance(item, dict):
                    continue
                html = str(item.get("pred_html") or item.get("table_html") or "")
                table_txt = _html_table_to_text(html)
                if not table_txt:
                    continue
                extra_table_texts.append(table_txt)
                table_fig = next((f for f in figures if f.type == FigureType.TABLE and f.table_data is None), None)
                if table_fig is not None:
                    table_fig.table_data = table_txt
                else:
                    norm_bbox = _norm_bbox(item.get("bbox") or item.get("coordinate"), width, height)
                    figures.append(
                        FigureRecord(
                            type=FigureType.TABLE,
                            bbox=norm_bbox,
                            confidence=1.0,
                            dominant_colors=[],
                            table_data=table_txt,
                        )
                    )
            if extra_table_texts:
                missing = [t for t in extra_table_texts if t not in full_text]
                if missing:
                    full_text = "\n".join(p for p in (full_text, *missing) if p).strip()

        # 4b. When OCR_TABLE_RECOGNITION=0, harvest already-computed overall_ocr_res lines inside table boxes.
        overall = layout_data.get("overall_ocr_res")
        if table_rects and not table_list and isinstance(overall, dict):
            rec_texts = overall.get("rec_texts") or []
            rec_boxes = overall.get("rec_boxes") or overall.get("dt_polys") or []
            rec_scores = overall.get("rec_scores") or []
            matched_by_fig: List[List[Tuple[Tuple[float, float, float, float], str, float]]] = [[] for _ in table_rects]
            for idx, txt in enumerate(rec_texts):
                txt_str = str(txt or "").strip()
                if not txt_str or idx >= len(rec_boxes):
                    continue
                line_rect = _pixel_rect(rec_boxes[idx])
                if line_rect is None:
                    continue
                score = max(0.0, min(1.0, float(rec_scores[idx]) if idx < len(rec_scores) else 1.0))
                for fig_idx, (_, tbl_rect) in enumerate(table_rects):
                    if _center_in_rect(line_rect, tbl_rect):
                        matched_by_fig[fig_idx].append((line_rect, txt_str, score))
                        break
            added_table_lines: List[str] = []
            for fig_idx, matches in enumerate(matched_by_fig):
                if not matches:
                    continue
                matches.sort(key=lambda item: (0.5 * (item[0][1] + item[0][3]), item[0][0]))
                fig_lines = [m[1] for m in matches]
                fig_obj = table_rects[fig_idx][0]
                if fig_obj.table_data is None:
                    fig_obj.table_data = "\n".join(fig_lines)
                for line_rect, txt_str, score in matches:
                    if txt_str not in full_text:
                        added_table_lines.append(txt_str)
                    blocks.append(
                        OCRBlockRecord(
                            text=txt_str,
                            bbox=_norm_bbox(list(line_rect), width, height),
                            confidence=score,
                            is_formula=False,
                        )
                    )
            if added_table_lines:
                full_text = "\n".join(p for p in (full_text, *added_table_lines) if p).strip()

        # 5. Fallback to overall_ocr_res (line-level boxes + text) if no blocks extracted yet
        if not blocks and isinstance(overall, dict):
            rec_texts = overall.get("rec_texts") or []
            rec_boxes = overall.get("rec_boxes") or overall.get("dt_polys") or []
            rec_scores = overall.get("rec_scores") or []
            ocr_lines: List[str] = []
            for idx, txt in enumerate(rec_texts):
                txt_str = str(txt or "").strip()
                if not txt_str:
                    continue
                ocr_lines.append(txt_str)
                coord = rec_boxes[idx] if idx < len(rec_boxes) else None
                score = float(rec_scores[idx]) if idx < len(rec_scores) else 1.0
                blocks.append(
                    OCRBlockRecord(
                        text=txt_str,
                        bbox=_norm_bbox(coord, width, height),
                        confidence=max(0.0, min(1.0, score)),
                        is_formula=False,
                    )
                )
            if not full_text and ocr_lines:
                full_text = "\n".join(ocr_lines)

    # Synthesize full_text from non-formula blocks if markdown was empty
    if not full_text and blocks:
        full_text = "\n".join(b.text for b in blocks if not b.is_formula and b.text).strip()

    # Preserve formulas extracted from markdown even if layout blocks omitted or inline-wrapped them
    existing_fms = {b.latex for b in blocks if b.is_formula and b.latex}
    for f in formulas:
        if f and f not in existing_fms:
            existing_fms.add(f)
            blocks.append(
                OCRBlockRecord(
                    text=f,
                    bbox=[0.0, 0.0, 1.0, 1.0],
                    confidence=1.0,
                    is_formula=True,
                    latex=f,
                )
            )

    # Fallback to page-level blocks if per-line layout boxes were absent
    if not any(not b.is_formula for b in blocks) and full_text:
        blocks.insert(
            0,
            OCRBlockRecord(
                text=full_text,
                bbox=[0.0, 0.0, 1.0, 1.0],
                confidence=1.0,
                is_formula=False,
            ),
        )

    return {
        "full_text": full_text,
        "formulas": formulas,
        "blocks": blocks,
        "figures": figures,
        "markdown": str(raw_md or ""),
    }


def _edge_energy(gray: np.ndarray) -> float:
    """Horizontal gradient energy used to verify content was added rather than erased."""
    if gray.size < 4:
        return 0.0
    return float(np.abs(np.diff(gray.astype(np.int16), axis=1)).mean())


def _remap_crop_bbox(bbox: List[float], crop_box: Tuple[int, int, int, int], full_w: int, full_h: int) -> List[float]:
    cx1, cy1, cx2, cy2 = crop_box
    cw, ch = max(1, cx2 - cx1), max(1, cy2 - cy1)
    return [
        max(0.0, min(1.0, (cx1 + bbox[0] * cw) / max(1, full_w))),
        max(0.0, min(1.0, (cy1 + bbox[1] * ch) / max(1, full_h))),
        max(0.0, min(1.0, (cx1 + bbox[2] * cw) / max(1, full_w))),
        max(0.0, min(1.0, (cy1 + bbox[3] * ch) / max(1, full_h))),
    ]


def _overlaps_previous_text(
    prev_res: Dict[str, Any],
    changed: Tuple[float, float, float, float],
    min_block_share: float = 0.2,
) -> bool:
    """
    Whether a changed region (normalized x1, y1, x2, y2) covers text the previous slide
    already had: at least min_block_share of some text block's area lies inside it.
    Page-sized fallback blocks (no real position) count as covering everything.
    """
    cx1, cy1, cx2, cy2 = changed
    for block in prev_res.get("blocks") or []:
        if not getattr(block, "text", "").strip():
            continue
        bx1, by1, bx2, by2 = block.bbox
        area = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
        if area >= 0.9:
            return True
        if area <= 0.0:
            continue
        ix = max(0.0, min(cx2, bx2) - max(cx1, bx1))
        iy = max(0.0, min(cy2, by2) - max(cy1, by1))
        if ix * iy >= min_block_share * area:
            return True
    return False


def _merge_incremental_result(
    prev_res: Dict[str, Any],
    crop_res: Dict[str, Any],
    crop_box: Tuple[int, int, int, int],
    full_w: int,
    full_h: int,
) -> Dict[str, Any]:
    """Merge newly OCR'd changed-region lines/formulas/figures into a copy of the previous slide's output."""
    prev_text = prev_res.get("full_text", "")
    prev_lines = {line.strip().lower() for line in prev_text.splitlines() if line.strip()}
    new_lines: List[str] = []
    for line in (crop_res.get("full_text") or "").splitlines():
        clean = line.strip()
        if clean and clean.lower() not in prev_lines and clean.lower() not in prev_text.lower():
            new_lines.append(clean)
            prev_lines.add(clean.lower())
    merged_text = "\n".join(p for p in (prev_text, *new_lines) if p).strip()

    merged_formulas = list(prev_res.get("formulas") or [])
    for f in crop_res.get("formulas") or []:
        if f and f not in merged_formulas:
            merged_formulas.append(f)

    merged_blocks = [b.model_copy(deep=True) for b in (prev_res.get("blocks") or [])]
    seen_block_texts = {b.text.strip().lower() for b in merged_blocks if b.text}
    for b in crop_res.get("blocks") or []:
        if b.text.strip().lower() in seen_block_texts:
            continue
        remapped = b.model_copy(deep=True)
        remapped.bbox = _remap_crop_bbox(b.bbox, crop_box, full_w, full_h)
        merged_blocks.append(remapped)
        seen_block_texts.add(b.text.strip().lower())

    merged_figs = [fig.model_copy(deep=True) for fig in (prev_res.get("figures") or [])]
    for fig in crop_res.get("figures") or []:
        remapped_fig = fig.model_copy(deep=True)
        remapped_fig.bbox = _remap_crop_bbox(fig.bbox, crop_box, full_w, full_h)
        merged_figs.append(remapped_fig)

    return {
        "full_text": merged_text,
        "formulas": merged_formulas,
        "blocks": merged_blocks,
        "figures": merged_figs,
        "markdown": prev_res.get("markdown", ""),
    }


class _PPStructureV3Singleton:
    """
    Shared model singleton for PPStructureV3 to avoid duplicate model loading in memory
    and avoid re-running inference on the same keyframe image between OCR and Figure stages.
    """
    _engine: Any = None
    _loaded_formula_model: Optional[str] = None
    _loaded_device: Optional[str] = None
    _loaded_cpu_threads: Optional[int] = None  # None: Paddle's default / unknown
    _loaded_text_tier: Optional[str] = None
    _loaded_layout_model: Optional[str] = None
    # Small LRU of parsed results keyed by keyframe. The orchestrator runs OCR and figure
    # detection back to back for each slide, so one entry per in-flight job is enough;
    # a few spare entries keep concurrent ingestion jobs from evicting each other's
    # result between those two calls (which would re-run inference).
    CACHE_SIZE = 8
    _cache: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    # Per-directory previous full-OCR slide (thumb, bgr, result) for incremental animation OCR.
    _prev_slides: "OrderedDict[str, Tuple[np.ndarray, np.ndarray, Dict[str, Any]]]" = OrderedDict()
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
        target_tier = _ocr_text_tier(target_device)
        target_layout = _ocr_layout_model(target_device)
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
            or cls._loaded_text_tier not in (None, target_tier)
            or cls._loaded_layout_model not in (None, target_layout)
            or threads_changed
        ):
            # Avoid blocking startup on PaddleX remote host connectivity checks when offline/local.
            os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
            try:
                from paddleocr import PPStructureV3
            except ImportError as exc:
                raise ImportError(
                    "paddleocr is required for real OCR/Layout processing. "
                    "Install with: pip install paddlepaddle paddleocr>=3.7.0"
                ) from exc

            init_kwargs = _build_ppstructure_kwargs(
                PPStructureV3,
                target_model=target_model,
                target_device=target_device,
                target_threads=target_threads,
                text_tier=target_tier,
                layout_model=target_layout,
            )
            logger.info(
                "Initializing PPStructureV3 (layout=%s, text=%s, formula=%s, device=%s, cpu_threads=%s, table=%s)...",
                init_kwargs.get("layout_detection_model_name", "default"),
                target_tier,
                target_model,
                target_device,
                target_threads or "default",
                init_kwargs.get("use_table_recognition", "default"),
            )
            cls._engine = PPStructureV3(**init_kwargs)
            cls._loaded_formula_model = target_model
            cls._loaded_device = target_device
            cls._loaded_cpu_threads = target_threads
            cls._loaded_text_tier = target_tier
            cls._loaded_layout_model = target_layout
            cls._cache.clear()

        return cls._engine

    @classmethod
    def _try_incremental(
        cls,
        engine: Any,
        dir_key: str,
        cur_bgr: np.ndarray,
        max_diff_ratio: float,
    ) -> Optional[Dict[str, Any]]:
        """
        If the current slide differs only in a small localized region (e.g. a newly
        revealed bullet point), OCR only that crop and merge into the prior slide's result.
        Returns None when a full-frame OCR pass is needed.
        """
        import cv2

        cur_h, cur_w = cur_bgr.shape[:2]
        if min(cur_h, cur_w) < 400:
            return None
        cur_thumb = cv2.resize(cv2.cvtColor(cur_bgr, cv2.COLOR_BGR2GRAY), (320, 180), interpolation=cv2.INTER_AREA)

        prev = cls._prev_slides.get(dir_key)
        if prev is None or max_diff_ratio <= 0.0:
            return None
        prev_thumb, prev_bgr, prev_res = prev
        if prev_bgr.shape[:2] != (cur_h, cur_w):
            return None

        mask = cv2.absdiff(prev_thumb, cur_thumb) > 20
        changed_ratio = float(np.count_nonzero(mask)) / float(mask.size)
        if changed_ratio == 0.0:
            return {
                "full_text": prev_res.get("full_text", ""),
                "formulas": list(prev_res.get("formulas") or []),
                "blocks": [b.model_copy(deep=True) for b in (prev_res.get("blocks") or [])],
                "figures": [f.model_copy(deep=True) for f in (prev_res.get("figures") or [])],
                "markdown": prev_res.get("markdown", ""),
            }
        if changed_ratio > max_diff_ratio:
            return None

        ys, xs = np.where(mask)
        if ys.size == 0 or xs.size == 0:
            return None
        # Only new content in empty space can be merged. If the change lands on text the
        # previous slide already had (a word edited in place), merging would keep the old
        # line as ghost text, so OCR the whole slide instead.
        changed_norm = (
            xs.min() / 320.0, ys.min() / 180.0, (xs.max() + 1) / 320.0, (ys.max() + 1) / 180.0
        )
        if _overlaps_previous_text(prev_res, changed_norm):
            return None
        pad = 24
        x1 = max(0, int(xs.min() * cur_w / 320.0) - pad)
        y1 = max(0, int(ys.min() * cur_h / 180.0) - pad)
        x2 = min(cur_w, int((xs.max() + 1) * cur_w / 320.0) + pad)
        y2 = min(cur_h, int((ys.max() + 1) * cur_h / 180.0) + pad)
        if (x2 - x1) < 64 or (y2 - y1) < 32:
            # Ensure minimum context around a tiny diff
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            x1, x2 = max(0, cx - 64), min(cur_w, cx + 64)
            y1, y2 = max(0, cy - 24), min(cur_h, cy + 24)

        prev_gray_crop = cv2.cvtColor(prev_bgr[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        cur_crop = cur_bgr[y1:y2, x1:x2]
        cur_gray_crop = cv2.cvtColor(cur_crop, cv2.COLOR_BGR2GRAY)
        # If content was erased rather than added/modified, do a full-page OCR to avoid ghost text.
        if _edge_energy(cur_gray_crop) < _edge_energy(prev_gray_crop) * 0.8:
            return None

        try:
            raw_res = engine.predict(cur_crop)[0]
        except TypeError:
            return None
        crop_res = _parse_ppstructure_result(raw_res, width=x2 - x1, height=y2 - y1)
        return _merge_incremental_result(prev_res, crop_res, (x1, y1, x2, y2), cur_w, cur_h)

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
        max_side = _ocr_max_side()
        if isinstance(image, (str, Path)):
            resolved = Path(image).resolve()
            try:
                mtime = resolved.stat().st_mtime_ns  # a rewritten keyframe is a new entry
            except OSError:
                mtime = 0
            cache_key = f"{resolved}|{mtime}|{max_side}"
        elif isinstance(image, np.ndarray):
            cache_key = f"ndarray_{id(image)}_{image.shape}|{max_side}"
        else:
            cache_key = f"{image}|{max_side}"

        cached = cls._cache.get(cache_key)
        if cached is not None:
            cls._cache.move_to_end(cache_key)
            return cached

        engine = cls.get_engine(formula_model=formula_model, device=device, cpu_threads=cpu_threads)

        img_input, width, height = _prepare_ocr_image(image, max_side=max_side)

        parsed_output: Optional[Dict[str, Any]] = None
        dir_key: Optional[str] = None
        cur_bgr: Optional[np.ndarray] = None
        diff_limit = _ocr_diff_max_ratio()
        if diff_limit > 0.0 and isinstance(image, (str, Path)):
            import cv2

            dir_key = str(Path(image).resolve().parent)
            cur_bgr = img_input if isinstance(img_input, np.ndarray) else _imread_bgr(img_input)
            if cur_bgr is not None:
                parsed_output = cls._try_incremental(engine, dir_key, cur_bgr, max_diff_ratio=diff_limit)

        if parsed_output is None:
            raw_res = engine.predict(img_input)[0]
            parsed_output = _parse_ppstructure_result(raw_res, width=width, height=height)

        if dir_key is not None and cur_bgr is not None:
            import cv2

            thumb = cv2.resize(cv2.cvtColor(cur_bgr, cv2.COLOR_BGR2GRAY), (320, 180), interpolation=cv2.INTER_AREA)
            cls._prev_slides[dir_key] = (thumb, cur_bgr, parsed_output)
            cls._prev_slides.move_to_end(dir_key)
            while len(cls._prev_slides) > 4:
                cls._prev_slides.popitem(last=False)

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
