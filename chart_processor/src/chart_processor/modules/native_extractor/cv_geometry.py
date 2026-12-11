"""Background-agnostic OpenCV geometry, color palette, and spatial token grouping."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

_NUM_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:%|k|m|b)?$", re.IGNORECASE)
_NOISE_TOKEN_RE = re.compile(r"^[\W_]+$")
_CJK_ONLY_RE = re.compile(r"^[\u4e00-\u9fff]+$")


def _is_noise_token(text: str) -> bool:
    """Filter isolated punctuation strokes and accidental 1-2 char CJK glyph reads."""
    if not text or _NOISE_TOKEN_RE.match(text):
        return True
    if len(text) == 1 and text in ("-", "|", "_", ".", ","):
        return True
    if len(text) <= 2 and _CJK_ONLY_RE.match(text):
        return True
    return False


def is_numeric_tick(text: str) -> bool:
    """Return True if token looks like a numeric axis tick (e.g. '30', '-2.5', '100%')."""
    t = text.strip().replace(",", "")
    if not t:
        return False
    return bool(_NUM_RE.match(t))


def parse_numeric_value(text: str) -> Optional[float]:
    """Parse a numeric axis tick string into a float when possible."""
    t = text.strip().replace(",", "")
    if not _NUM_RE.match(t):
        return None
    mult = 1.0
    low = t.lower()
    if low.endswith("%"):
        t = t[:-1]
    elif low.endswith("k"):
        t, mult = t[:-1], 1e3
    elif low.endswith("m"):
        t, mult = t[:-1], 1e6
    elif low.endswith("b"):
        t, mult = t[:-1], 1e9
    try:
        return float(t) * mult
    except ValueError:
        return None


def extract_foreground_colors(bgr: np.ndarray, max_colors: int = 4) -> List[str]:
    """Extract dominant chromatic foreground colors (works on dark and white backgrounds)."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mask = (hsv[:, :, 1] > 45) & (hsv[:, :, 2] > 50)
    hues = hsv[:, :, 0][mask]
    if len(hues) > 60:
        bins = [
            ("red", ((hues <= 10) | (hues >= 170))),
            ("orange", ((hues > 10) & (hues <= 22))),
            ("yellow", ((hues > 22) & (hues <= 35))),
            ("green", ((hues > 35) & (hues <= 82))),
            ("cyan", ((hues > 82) & (hues <= 102))),
            ("blue", ((hues > 102) & (hues <= 130))),
            ("purple", ((hues > 130) & (hues < 170))),
        ]
        total_fg = float(len(hues))
        scored = [(name, float(np.sum(cond)) / total_fg) for name, cond in bins]
        colors = [n for n, frac in sorted(scored, key=lambda x: -x[1]) if frac >= 0.08][:max_colors]
        if colors:
            return colors

    # Monochrome fallback based on background luminance
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    return ["white"] if float(np.median(gray)) < 128.0 else ["black"]


def detect_plot_structure(bgr: np.ndarray) -> Dict[str, Any]:
    """Detect plot axes bounding box, line/grid primitives, and filled bar candidates."""
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bg_val = int(np.median(gray))
    fg = (np.abs(gray.astype(np.int16) - bg_val) > 25).astype(np.uint8) * 255

    hk = cv2.getStructuringElement(cv2.MORPH_RECT, (max(20, w // 12), 1))
    vk = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(20, h // 10)))
    h_lines_img = cv2.morphologyEx(fg, cv2.MORPH_OPEN, hk)
    v_lines_img = cv2.morphologyEx(fg, cv2.MORPH_OPEN, vk)

    h_cnts, _ = cv2.findContours(h_lines_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    v_cnts, _ = cv2.findContours(v_lines_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    h_boxes = [cv2.boundingRect(c) for c in h_cnts if cv2.boundingRect(c)[2] > 0.15 * w]
    v_boxes = [cv2.boundingRect(c) for c in v_cnts if cv2.boundingRect(c)[3] > 0.15 * h]

    axes_mask = cv2.add(h_lines_img, v_lines_img)
    cnts, _ = cv2.findContours(axes_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    valid = [
        cv2.boundingRect(c)
        for c in cnts
        if cv2.boundingRect(c)[2] > 0.15 * w and cv2.boundingRect(c)[3] > 0.12 * h
    ]
    plot_box: Optional[Tuple[int, int, int, int]] = None
    if valid:
        x1 = min(b[0] for b in valid)
        y1 = min(b[1] for b in valid)
        x2 = max(b[0] + b[2] for b in valid)
        y2 = max(b[1] + b[3] for b in valid)
        plot_box = (x1, y1, x2, y2)

    # Detect solid filled rectangular bars (vertical or horizontal) on chromatic/contrast mask
    bar_k = cv2.getStructuringElement(
        cv2.MORPH_RECT, (max(8, w // 45), max(10, h // 22))
    )
    solid_bars = cv2.morphologyEx(fg, cv2.MORPH_OPEN, bar_k)
    b_cnts, _ = cv2.findContours(solid_bars, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    bar_rects = []
    for c in b_cnts:
        bx, by, bw, bh = cv2.boundingRect(c)
        area = bw * bh
        # Ignore full-slide frame artifacts; focus on genuine bar-sized filled rectangles
        if 0.002 * (w * h) <= area <= 0.22 * (w * h):
            roi = fg[by : by + bh, bx : bx + bw]
            fill_ratio = float(np.count_nonzero(roi)) / max(1, area)
            if fill_ratio > 0.65:
                bar_rects.append((bx, by, bw, bh))

    has_bars = len(bar_rects) >= 3
    shapes: List[str] = []
    if has_bars:
        shapes.append("bars")
    if len(h_boxes) >= 1 and len(v_boxes) >= 1:
        shapes.append("axes")
    if len(h_boxes) >= 4 and len(v_boxes) >= 4:
        shapes.append("grid")
    if not shapes:
        shapes.append("curves/lines" if (h_boxes or v_boxes) else "diagram")

    return {
        "plot_box": plot_box,
        "h_line_count": len(h_boxes),
        "v_line_count": len(v_boxes),
        "bar_count": len(bar_rects),
        "has_bars": has_bars,
        "shapes": shapes,
    }


def _dedupe_preserve_order(items: Sequence[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for item in items:
        key = item.strip()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out


def group_chart_tokens(
    tokens: Sequence[Any],
    w: int,
    h: int,
    plot_box: Optional[Tuple[int, int, int, int]],
) -> Dict[str, Any]:
    """Spatially group OCR tokens into title, x/y axes, ticks, range, and inside/legend cues."""
    px1, py1, px2, py2 = (
        plot_box if plot_box else (int(0.12 * w), int(0.15 * h), int(0.92 * w), int(0.85 * h))
    )

    title_items: List[Tuple[float, float, str]] = []
    y_items: List[Tuple[float, str, bool]] = []
    x_items: List[Tuple[float, str]] = []
    inside_items: List[Tuple[float, float, str]] = []

    top_cut = max(py1 - 0.015 * h, 0.13 * h)
    left_cut = px1 + 0.045 * w
    bottom_cut = py2 - 0.025 * h

    for tok in tokens:
        txt = tok.text.strip()
        if _is_noise_token(txt):
            continue
        bx1, by1, bx2, by2 = tok.bbox
        cx, cy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
        is_rot_y = getattr(tok, "source", "") == "rotated_y"

        # 1. Explicit rotated left-margin Y-axis label or left-edge Y tick/label
        if is_rot_y or (cx < left_cut and by2 > py1 - 0.04 * h and by1 < py2 + 0.03 * h):
            # Guard against top Y-tick (e.g. '30' right at py1) slipping into title
            y_items.append((by1, txt, is_rot_y))
        # 2. Title band (must not be a lone left-aligned numeric Y tick)
        elif cy < top_cut and not (is_numeric_tick(txt) and cx < px1 + 0.08 * w):
            title_items.append((by1, bx1, txt))
        # 3. Bottom X-axis band
        elif cy > bottom_cut:
            x_items.append((bx1, txt))
        # 4. Left margin even slightly right if explicitly numeric column stacked vertically
        elif cx < px1 + 0.04 * w:
            y_items.append((by1, txt, False))
        # 5. Plot interior (legends, bar labels, function callouts)
        else:
            inside_items.append((by1, bx1, txt))

    title_items.sort()
    y_items.sort(key=lambda item: item[0])
    x_items.sort(key=lambda item: item[0])
    inside_items.sort()

    title_text = " ".join(item[2] for item in title_items).strip() or None

    y_all = _dedupe_preserve_order([item[1] for item in y_items])
    y_ticks: List[str] = []
    y_label_parts: List[str] = []
    y_nums: List[float] = []
    for _, txt, is_rot in y_items:
        val = parse_numeric_value(txt)
        if val is not None and not is_rot:
            y_ticks.append(txt)
            y_nums.append(val)
        else:
            y_label_parts.append(txt)

    x_all = _dedupe_preserve_order([item[1] for item in x_items])
    x_ticks: List[str] = []
    x_cats: List[str] = []
    x_nums: List[float] = []
    for _, txt in x_items:
        val = parse_numeric_value(txt)
        if val is not None:
            x_ticks.append(txt)
            x_nums.append(val)
        else:
            x_cats.append(txt)

    inside_tokens = _dedupe_preserve_order([item[2] for item in inside_items])

    # Identify concise symbolic/named series cues from plot interior (avoid plain tick numbers)
    series_names: List[str] = []
    for txt in inside_tokens:
        if parse_numeric_value(txt) is None and len(txt) >= 2:
            series_names.append(txt)

    return {
        "title": title_text,
        "y_axis_tokens": y_all,
        "y_axis_label": " ".join(_dedupe_preserve_order(y_label_parts)) or None,
        "y_ticks": _dedupe_preserve_order(y_ticks),
        "y_range": [min(y_nums), max(y_nums)] if len(set(y_nums)) >= 2 else None,
        "x_axis_tokens": x_all,
        "x_axis_label": (
            x_cats[-1] if (x_cats and len(x_ticks) >= 2 and len(x_cats) <= 2) else None
        ),
        "x_ticks": _dedupe_preserve_order(x_ticks),
        "x_categories": _dedupe_preserve_order(x_cats),
        "x_range": [min(x_nums), max(x_nums)] if len(set(x_nums)) >= 2 else None,
        "inside_tokens": inside_tokens,
        "series_names": _dedupe_preserve_order(series_names)[:10],
    }
