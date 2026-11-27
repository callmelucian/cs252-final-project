"""Unit tests for two-tier CPU resolution guardrails and image operations."""

import numpy as np
import pytest
from PIL import Image
from chart_processor.core.image_ops import (
    get_detection_frame,
    prepare_chart_crop,
    annotate_detections,
    to_bgr_array,
    to_rgb_image,
)


def test_get_detection_frame_downscale_preserves_aspect_ratio():
    """Verify that a 1920x1080 slide is downscaled to max 640px while preserving 16:9 ratio."""
    raw_1080p = np.zeros((1080, 1920, 3), dtype=np.uint8)
    downscaled = get_detection_frame(raw_1080p, max_size=640)

    h, w = downscaled.shape[:2]
    assert max(h, w) == 640
    assert w == 640
    assert h == 360  # 1920 / 1080 = 16:9 -> 640 / 360 = 16:9


def test_get_detection_frame_no_upscale():
    """Verify that images smaller than max_size are not resized."""
    small_frame = np.zeros((400, 500, 3), dtype=np.uint8)
    res = get_detection_frame(small_frame, max_size=640)
    assert res.shape == (400, 500, 3)


def test_prepare_chart_crop_crops_correct_region():
    """Verify cropping extracts normalized bounding box from original frame."""
    frame = np.zeros((1000, 1000, 3), dtype=np.uint8)
    # Fill target subregion with distinct color
    frame[200:600, 300:700] = (0, 255, 0)

    bbox = (0.3, 0.2, 0.7, 0.6)  # x1=300, y1=200, x2=700, y2=600
    crop_pil = prepare_chart_crop(frame, bbox, max_pixels=589824)

    assert isinstance(crop_pil, Image.Image)
    crop_arr = np.array(crop_pil)
    # Target region should be Green (RGB: [0, 255, 0])
    assert crop_arr.shape == (400, 400, 3)
    assert np.all(crop_arr[:, :] == [0, 255, 0])


def test_prepare_chart_crop_bounds_excessive_pixels():
    """Verify that a giant crop (e.g. from 4K frame) is bounded to max_pixels."""
    giant_frame = np.zeros((2000, 2000, 3), dtype=np.uint8)
    # Crop the whole frame (4,000,000 pixels)
    bbox = (0.0, 0.0, 1.0, 1.0)
    max_pixels = 768 * 768  # 589,824 pixels

    crop_pil = prepare_chart_crop(giant_frame, bbox, max_pixels=max_pixels)
    total_crop_pixels = crop_pil.width * crop_pil.height

    assert total_crop_pixels <= max_pixels + 100  # Within rounding margin
    assert crop_pil.width <= 768
    assert crop_pil.height <= 768


def test_annotate_detections():
    """Verify annotate_detections draws on the frame without mutating the original."""
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    detections = [((0.1, 0.1, 0.9, 0.9), "chart", 0.95)]

    annotated = annotate_detections(frame, detections)
    # Original should remain all zeros
    assert np.all(frame == 0)
    # Annotated should have non-zero green pixels
    assert np.any(annotated > 0)


def test_real_lecture_slide_loading(real_lecture_slide_path):
    """Verify real classroom test fixture image loads and rescales properly."""
    bgr = to_bgr_array(str(real_lecture_slide_path))
    assert bgr.shape == (768, 1376, 3)

    det_frame = get_detection_frame(bgr, max_size=640)
    h, w = det_frame.shape[:2]
    assert max(h, w) == 640
