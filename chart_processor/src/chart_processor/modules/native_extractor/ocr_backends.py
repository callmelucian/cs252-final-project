"""Lightweight CPU OCR backends and left-margin vertical Y-label recovery."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from .cv_geometry import is_numeric_tick

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OCRToken:
    """A single recognized text span with bounding box in pixel coordinates."""

    text: str
    bbox: Tuple[float, float, float, float]
    confidence: float = 1.0
    source: str = "horizontal"


class BaseOCRBackend:
    """Minimal protocol for CPU OCR backends."""

    name: str = "base"

    def predict_bgr(self, bgr: np.ndarray) -> List[OCRToken]:
        raise NotImplementedError


class RapidOCREngine(BaseOCRBackend):
    """PP-OCRv4 ONNX CPU backend via rapidocr-onnxruntime."""

    name = "rapidocr"

    def __init__(self) -> None:
        self._engine = None
        self._init_attempted = False

    def _load(self) -> None:
        if self._engine is not None or self._init_attempted:
            return
        self._init_attempted = True
        try:
            from rapidocr_onnxruntime import RapidOCR

            self._engine = RapidOCR()
        except Exception as exc:
            logger.warning(f"RapidOCR unavailable: {exc}; returning empty OCR tokens.")
            self._engine = None

    def predict_bgr(self, bgr: np.ndarray) -> List[OCRToken]:
        self._load()
        if self._engine is None:
            return []
        result, _ = self._engine(bgr)
        tokens: List[OCRToken] = []
        if not result:
            return tokens
        for box, txt, conf in result:
            xs = [float(pt[0]) for pt in box]
            ys = [float(pt[1]) for pt in box]
            tokens.append(
                OCRToken(
                    text=str(txt),
                    bbox=(min(xs), min(ys), max(xs), max(ys)),
                    confidence=float(conf),
                    source="horizontal",
                )
            )
        return tokens


class WinOCREngine(BaseOCRBackend):
    """Windows native Media OCR backend via winocr."""

    name = "winocr"

    def __init__(self, lang: str = "en") -> None:
        self.lang = lang
        self._winocr = None
        self._init_attempted = False

    def _load(self) -> None:
        if self._winocr is not None or self._init_attempted:
            return
        self._init_attempted = True
        try:
            import winocr

            self._winocr = winocr
        except Exception as exc:
            logger.warning(f"winocr unavailable: {exc}; returning empty OCR tokens.")
            self._winocr = None

    def predict_bgr(self, bgr: np.ndarray) -> List[OCRToken]:
        self._load()
        if self._winocr is None:
            return []
        h, w = bgr.shape[:2]
        pil_rgb = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        try:
            res = asyncio.run(
                self._winocr.to_coroutine(self._winocr.recognize_pil(pil_rgb, self.lang))
            )
        except Exception as exc:
            logger.warning(f"winocr execution failed: {exc}")
            return []
        tokens: List[OCRToken] = []
        for line in res.lines:
            if line.words:
                xs = [float(wd.bounding_rect.x) for wd in line.words]
                ys = [float(wd.bounding_rect.y) for wd in line.words]
                x2s = [float(wd.bounding_rect.x + wd.bounding_rect.width) for wd in line.words]
                y2s = [float(wd.bounding_rect.y + wd.bounding_rect.height) for wd in line.words]
                bbox = (min(xs), min(ys), max(x2s), max(y2s))
            else:
                bbox = (0.0, 0.0, float(w), float(h))
            tokens.append(OCRToken(text=line.text, bbox=bbox, confidence=1.0, source="horizontal"))
        return tokens


class OnnxTREngine(BaseOCRBackend):
    """DocTR ONNX CPU backend via onnxtr."""

    name = "onnxtr"

    def __init__(self) -> None:
        self._predictor = None
        self._init_attempted = False

    def _load(self) -> None:
        if self._predictor is not None or self._init_attempted:
            return
        self._init_attempted = True
        try:
            from onnxtr.models import ocr_predictor

            self._predictor = ocr_predictor()
        except Exception as exc:
            logger.warning(f"OnnxTR unavailable: {exc}; returning empty OCR tokens.")
            self._predictor = None

    def predict_bgr(self, bgr: np.ndarray) -> List[OCRToken]:
        self._load()
        if self._predictor is None:
            return []
        h, w = bgr.shape[:2]
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        res = self._predictor([rgb])
        tokens: List[OCRToken] = []
        for page in res.pages:
            for block in page.blocks:
                for line in block.lines:
                    txt = " ".join(word.value for word in line.words).strip()
                    if not txt:
                        continue
                    (x1, y1), (x2, y2) = line.geometry
                    tokens.append(
                        OCRToken(
                            text=txt,
                            bbox=(x1 * w, y1 * h, x2 * w, y2 * h),
                            confidence=1.0,
                            source="horizontal",
                        )
                    )
        return tokens


class NullOCREngine(BaseOCRBackend):
    """No-op OCR engine for offline unit tests."""

    name = "none"

    def predict_bgr(self, bgr: np.ndarray) -> List[OCRToken]:
        return []


def create_ocr_engine(name: str = "rapidocr", offline_mode: bool = False) -> BaseOCRBackend:
    """Instantiate a lightweight CPU OCR engine by name."""
    if offline_mode or name.lower() in ("none", "null", "off"):
        return NullOCREngine()
    key = name.strip().lower()
    if key in ("winocr", "windows"):
        return WinOCREngine()
    if key in ("onnxtr", "doctr"):
        return OnnxTREngine()
    return RapidOCREngine()


def extract_left_margin_rotated_tokens(
    engine: BaseOCRBackend,
    bgr: np.ndarray,
    plot_box: Optional[Tuple[int, int, int, int]] = None,
) -> List[OCRToken]:
    """Recover bottom-to-top vertical Y-axis labels from a narrow left-margin strip."""
    h, w = bgr.shape[:2]
    if w < 32 or h < 32:
        return []

    strip_x2 = (
        max(28, min(w, int(plot_box[0])))
        if plot_box is not None and plot_box[0] >= 20
        else min(w, int(0.10 * w))
    )
    strip = bgr[:, :strip_x2]
    # Rotate 90 deg clockwise so bottom-to-top vertical axis text becomes horizontal upright
    rot = cv2.rotate(strip, cv2.ROTATE_90_CLOCKWISE)

    scale = 2.0 if rot.shape[0] < 100 else 1.0
    if scale > 1.0:
        rot_proc = cv2.resize(
            rot,
            (int(rot.shape[1] * scale), int(rot.shape[0] * scale)),
            interpolation=cv2.INTER_CUBIC,
        )
    else:
        rot_proc = rot

    pad = 16
    bg_color = [int(np.median(rot_proc[:, :, c])) for c in range(3)]
    rot_padded = cv2.copyMakeBorder(
        rot_proc, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=bg_color
    )

    raw_tokens = engine.predict_bgr(rot_padded)
    recovered: List[OCRToken] = []
    for tok in raw_tokens:
        txt = tok.text.strip()
        if len(txt) < 2 or is_numeric_tick(txt):
            continue
        # Require at least one alphabetic or Greek/math letter so rotated gridlines aren't read
        if not any(ch.isalpha() for ch in txt):
            continue

        rx1 = max(0.0, (tok.bbox[0] - pad) / scale)
        ry1 = max(0.0, (tok.bbox[1] - pad) / scale)
        rx2 = max(rx1 + 1.0, (tok.bbox[2] - pad) / scale)
        ry2 = max(ry1 + 1.0, (tok.bbox[3] - pad) / scale)

        # Map rotated strip coords (W_rot = h, H_rot = strip_x2) back to original strip coords
        ox1 = max(0.0, strip_x2 - ry2)
        oy1 = max(0.0, rx1)
        ox2 = min(float(strip_x2), strip_x2 - ry1)
        oy2 = min(float(h), rx2)

        recovered.append(
            OCRToken(
                text=txt,
                bbox=(ox1, oy1, ox2, oy2),
                confidence=tok.confidence,
                source="rotated_y",
            )
        )
    return recovered
