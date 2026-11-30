"""Pytest fixtures and synthetic slide generators for Chart Processor test suite."""

import os
from pathlib import Path

# The suite runs without VLM weights: let extractors return their built-in sample
# output (outside tests a missing model raises ExtractionError instead).
os.environ.setdefault("CHART_PROCESSOR_ALLOW_MOCK", "1")

from typing import List
import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    """Return path to tests/fixtures directory."""
    return Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def real_lecture_slide_path(fixtures_dir: Path) -> Path:
    """Path to the real classroom lecture test image."""
    slide_path = fixtures_dir / "slides" / "image_b973d7c2.jpg"
    assert slide_path.exists(), f"Sample test slide not found at {slide_path}"
    return slide_path


@pytest.fixture
def synthetic_text_only_slide() -> np.ndarray:
    """Generate a clean 1920x1080 slide containing only title and text (no figures)."""
    img = np.ones((1080, 1920, 3), dtype=np.uint8) * 245  # Off-white

    # Title
    cv2.putText(img, "Introduction to Machine Learning", (120, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.8, (20, 20, 20), 3)
    # Bullets
    bullets = [
        "- Supervised vs Unsupervised Learning",
        "- Loss Functions and Empirical Risk Minimization",
        "- Overfitting, Regularization, and Cross-Validation",
        "- Optimization via Stochastic Gradient Descent",
    ]
    for i, text in enumerate(bullets):
        cv2.putText(img, text, (150, 320 + i * 110), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (50, 50, 50), 2)

    return img


@pytest.fixture
def synthetic_bar_chart_slide() -> np.ndarray:
    """Generate a 1920x1080 slide containing a distinct bar chart."""
    img = np.ones((1080, 1920, 3), dtype=np.uint8) * 255

    # Slide Title
    cv2.putText(img, "Model Accuracy Comparison", (100, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)

    # Chart Area (Bounding box roughly x: [400, 1500], y: [250, 850])
    # Axes
    cv2.line(img, (400, 850), (1500, 850), (80, 80, 80), 3)  # X axis
    cv2.line(img, (400, 850), (400, 250), (80, 80, 80), 3)   # Y axis

    # Draw 3 vertical bars: Blue, Red, Green
    bars = [
        ((480, 850), (620, 500), (220, 60, 40)),   # Model A (Blue in BGR)
        ((720, 850), (860, 380), (30, 40, 220)),   # Model B (Red in BGR)
        ((960, 850), (1100, 320), (40, 180, 40)),  # Model C (Green in BGR)
    ]
    for pt1, pt2, color in bars:
        cv2.rectangle(img, pt1, pt2, color, -1)

    # Axis labels
    cv2.putText(img, "Accuracy (%)", (300, 230), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
    cv2.putText(img, "Model A", (500, 890), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
    cv2.putText(img, "Model B", (740, 890), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
    cv2.putText(img, "Model C", (980, 890), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)

    return img


@pytest.fixture
def synthetic_occluded_frames_sequence(synthetic_bar_chart_slide: np.ndarray) -> List[np.ndarray]:
    """Generate 5 frames where a dark block (simulating a walking lecturer) moves across the chart."""
    frames = []
    base_slide = synthetic_bar_chart_slide.copy()

    # Lecturer positions across 5 frames (x-coordinates moving from left to right)
    x_positions = [300, 550, 800, 1050, 1300]
    for x in x_positions:
        frame = base_slide.copy()
        # Draw dark vertical box representing person (width 200, height 500)
        cv2.rectangle(frame, (x, 400), (x + 180, 950), (30, 30, 30), -1)
        frames.append(frame)

    return frames
