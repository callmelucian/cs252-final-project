"""Image manipulation and resolution guardrail utilities.

Implements two-tier resolution processing on CPU:
- Tier 1: Fast downsampling to max 640px for slide layout / person detection.
- Tier 2: Native-resolution bounding box crop, strictly bounded to max_pixels
  (default 589,824 ~ 768x768) before tensor upload to VRAM.
"""

from __future__ import annotations

import logging
from typing import Tuple, Union, List
import cv2
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


def to_bgr_array(image_input: Union[str, np.ndarray, Image.Image]) -> np.ndarray:
    """Normalize image input into a BGR numpy array (OpenCV format)."""
    if isinstance(image_input, str):
        img = cv2.imread(image_input)
        if img is None:
            raise FileNotFoundError(f"Failed to load image from path: {image_input}")
        return img
    elif isinstance(image_input, Image.Image):
        # PIL Image is RGB -> convert to BGR
        rgb = np.array(image_input)
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    elif isinstance(image_input, np.ndarray):
        return image_input
    else:
        raise ValueError(f"Unsupported image input type: {type(image_input)}")


def to_rgb_image(image_input: Union[str, np.ndarray, Image.Image]) -> Image.Image:
    """Normalize image input into an RGB PIL Image."""
    if isinstance(image_input, Image.Image):
        return image_input.convert("RGB")
    bgr = to_bgr_array(image_input)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb)


def get_detection_frame(raw_frame_bgr: np.ndarray, max_size: int = 640) -> np.ndarray:
    """Fast CPU downsampling of a full slide frame for YOLO / layout detection.

    Args:
        raw_frame_bgr: Uncompressed full-resolution frame in BGR format.
        max_size: Maximum dimension (width or height). Default 640.

    Returns:
        Rescaled BGR frame preserving aspect ratio.
    """
    h, w = raw_frame_bgr.shape[:2]
    longest_edge = max(h, w)
    if longest_edge <= max_size:
        return raw_frame_bgr

    scale = max_size / float(longest_edge)
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))

    # Use INTER_AREA for high-quality downsampling without aliasing
    return cv2.resize(raw_frame_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)


def prepare_chart_crop(
    raw_frame: Union[np.ndarray, Image.Image],
    bbox: Tuple[float, float, float, float],
    max_pixels: int = 589824,
) -> Image.Image:
    """Crop chart at native resolution from uncompressed frame, bounding max pixels.

    Args:
        raw_frame: Full pristine frame in RAM (BGR ndarray or PIL Image).
        bbox: Normalized bounding box (x1, y1, x2, y2) in range [0.0, 1.0].
        max_pixels: Maximum total pixels allowed for VLM ingestion (default 768x768 = 589,824).

    Returns:
        RGB PIL Image ready for VLM tokenization.
    """
    bgr = to_bgr_array(raw_frame)
    h, w = bgr.shape[:2]

    # Convert normalized [0, 1] to absolute pixel coordinates
    x1 = max(0, min(w - 1, int(round(bbox[0] * w))))
    y1 = max(0, min(h - 1, int(round(bbox[1] * h))))
    x2 = max(x1 + 1, min(w, int(round(bbox[2] * w))))
    y2 = max(y1 + 1, min(h, int(round(bbox[3] * h))))

    crop = bgr[y1:y2, x1:x2]
    crop_h, crop_w = crop.shape[:2]
    total_pixels = crop_h * crop_w

    # Downscale on CPU only if the crop exceeds the token budget
    if total_pixels > max_pixels:
        scale = (max_pixels / float(total_pixels)) ** 0.5
        new_w = max(1, int(round(crop_w * scale)))
        new_h = max(1, int(round(crop_h * scale)))
        crop = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_AREA)
        logger.debug(
            f"Crop exceeded max_pixels ({total_pixels} > {max_pixels}). "
            f"Rescaled from {crop_w}x{crop_h} to {new_w}x{new_h}."
        )

    # Convert BGR crop to RGB PIL Image
    rgb_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb_crop)


def annotate_detections(
    image: Union[np.ndarray, Image.Image],
    detections: List[Tuple[Tuple[float, float, float, float], str, float]],
) -> np.ndarray:
    """Draw bounding boxes and class labels on an image copy for visual validation.

    Args:
        image: Frame input.
        detections: List of ((x1, y1, x2, y2), label, confidence).

    Returns:
        Annotated BGR numpy array.
    """
    annotated = to_bgr_array(image).copy()
    h, w = annotated.shape[:2]

    for bbox, label, conf in detections:
        x1 = int(round(bbox[0] * w))
        y1 = int(round(bbox[1] * h))
        x2 = int(round(bbox[2] * w))
        y2 = int(round(bbox[3] * h))

        # Green bounding box
        cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 0), 2)
        text = f"{label} {conf:.2f}"
        cv2.putText(
            annotated,
            text,
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2,
            cv2.LINE_AA,
        )

    return annotated
