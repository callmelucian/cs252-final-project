"""
Abstract base class and default implementation for Module 1: Visual Slide Segmenter & Keyframe Extractor.
"""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List
from PIL import Image, ImageDraw

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import SegmentRecord


PASTEL_COLORS = [
    (70, 130, 180),   # Steel blue
    (60, 179, 113),   # Medium sea green
    (218, 112, 214),  # Orchid
    (244, 164, 96),   # Sandy brown
    (100, 149, 237),  # Cornflower blue
]


def generate_placeholder_keyframe(file_path: str, title: str, subtitle: str, color_idx: int = 0):
    """Generate a clean 640x360 placeholder keyframe image."""
    width, height = 640, 360
    color = PASTEL_COLORS[color_idx % len(PASTEL_COLORS)]
    img = Image.new("RGB", (width, height), color=color)
    draw = ImageDraw.Draw(img)

    card_margin = 30
    draw.rectangle([card_margin, card_margin, width - card_margin, height - card_margin], fill=(25, 30, 40))

    draw.text((50, 60), "LECTURE NAVIGATION SYSTEM", fill=(180, 200, 220))
    draw.text((50, 110), title[:40], fill=(255, 255, 255))
    draw.text((50, 160), subtitle[:55], fill=(200, 200, 200))
    draw.text((50, 280), "Prompt-Guided Slide Indexing", fill=(130, 150, 170))

    img.save(file_path, "JPEG", quality=85)


class BaseVisualSegmenter(BasePipelineStage, ABC):
    """Contract: video_path, min_duration, max_duration -> List[SegmentRecord]."""

    @property
    def name(self) -> str:
        return "visual_segmenter"

    @abstractmethod
    async def process(
        self,
        video_path: Path,
        keyframe_dir: Path,
        video_id: str,
        min_duration: float = 5.0,
        max_duration: float = 180.0,
    ) -> List[SegmentRecord]:
        pass


class DefaultVisualSegmenter(BaseVisualSegmenter):
    """
    Modular slide segmenter.
    Generates time-partitioned segments with keyframe images.
    Teammates can swap this with PySceneDetect / OpenCV pHash / TransNetV2.
    """

    async def process(
        self,
        video_path: Path,
        keyframe_dir: Path,
        video_id: str,
        min_duration: float = 5.0,
        max_duration: float = 180.0,
    ) -> List[SegmentRecord]:
        keyframe_dir.mkdir(parents=True, exist_ok=True)
        segment_duration = min(max_duration, 180.0)

        # 5 standard lecture slide intervals
        slide_titles = [
            ("Introduction & Overview", "Convolutional Neural Networks"),
            ("AlexNet Architecture", "8 layers, ReLU, Dropout"),
            ("VGGNet Comparison", "16 & 19 layers, 3x3 filters"),
            ("GoogLeNet Inception", "1x1 convolutions, parallel branches"),
            ("ResNet Deep Residual", "152 layers, skip connections"),
        ]

        records: List[SegmentRecord] = []
        for idx, (title, subtitle) in enumerate(slide_titles):
            seg_index = idx + 1
            start_t = idx * segment_duration
            end_t = (idx + 1) * segment_duration
            kf_filename = f"seg_{seg_index:03d}.jpg"
            kf_path = keyframe_dir / kf_filename

            generate_placeholder_keyframe(
                file_path=str(kf_path),
                title=f"Slide {seg_index}: {title}",
                subtitle=subtitle,
                color_idx=idx,
            )

            records.append(
                SegmentRecord(
                    index=seg_index,
                    start_time=start_t,
                    end_time=end_t,
                    keyframe_path=str(kf_path),
                    keyframe_hash=f"hash_{video_id}_{seg_index:03d}",
                )
            )

        return records
