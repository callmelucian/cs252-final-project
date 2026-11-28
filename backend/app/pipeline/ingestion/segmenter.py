"""
Abstract base class and implementations for Module 1: Visual Slide Segmenter & Keyframe Extractor.
Includes DefaultVisualSegmenter (mock baseline), PySceneDetectVisualSegmenter (ndhuy module),
and PHashVisualSegmenter (pHash visual fallback).
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple, Union
import numpy as np
from PIL import Image, ImageDraw

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import SegmentRecord

logger = logging.getLogger(__name__)

# progress_callback(done, total, unit, message)
ProgressCallback = Callable[[float, Optional[float], Optional[str], Optional[str]], None]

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


def dhash64(img_path: Union[str, Path]) -> str:
    """
    64-bit difference hash as 16 hex chars (from ndhuy's pipeline).
    Resizes grayscale image to 9x8 and compares adjacent horizontal pixels.
    """
    import cv2
    img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return "0" * 16
    small = cv2.resize(img, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def _grab_keyframe(video_path: Path, timestamp_sec: float, out_path: Path, threads: Optional[int] = None) -> bool:
    """
    Extract a single frame at timestamp_sec using ffmpeg if available,
    falling back to OpenCV VideoCapture.
    """
    import cv2

    ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if ffmpeg:
        try:
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-loglevel",
                    "error",
                    *(["-threads", str(threads)] if threads else []),
                    "-ss",
                    f"{timestamp_sec:.3f}",
                    "-i",
                    str(video_path),
                    "-frames:v",
                    "1",
                    "-q:v",
                    "2",
                    str(out_path),
                ],
                check=True,
                capture_output=True,
            )
            if out_path.exists() and out_path.stat().st_size > 0:
                return True
        except Exception:
            pass

    # OpenCV fallback
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return False

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    target_frame = int(round(timestamp_sec * fps))
    cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
    ok, frame = cap.read()
    if not ok:
        cap.set(cv2.CAP_PROP_POS_MSEC, timestamp_sec * 1000.0)
        ok, frame = cap.read()
    cap.release()

    if ok and frame is not None:
        cv2.imwrite(str(out_path), frame)
        return True
    return False


def _phash_hex(frame_gray: np.ndarray, hash_size: int = 8) -> str:
    """Compute a perceptual hash of a grayscale frame and return it as hex string."""
    img = Image.fromarray(frame_gray).resize(
        (hash_size * 4, hash_size * 4), Image.BILINEAR
    )
    pixels = np.array(img, dtype=np.float64)

    # Simplified 2D DCT via numpy (avoids heavy external dependency)
    dct_rows = np.fft.rfft(pixels, axis=1).real[:, :hash_size]
    dct_2d = np.fft.rfft(dct_rows, axis=0).real[:hash_size, :]

    median = np.median(dct_2d)
    bits = (dct_2d > median).flatten()
    hash_int = int("".join("1" if b else "0" for b in bits), 2)
    return f"{hash_int:0{hash_size * hash_size // 4}x}"


def _hamming(h1: str, h2: str) -> int:
    """Hamming distance between two hex hash strings."""
    n1, n2 = int(h1, 16), int(h2, 16)
    return bin(n1 ^ n2).count("1")


def _select_keyframe_index(
    diffs: Dict[int, float],
    start_sec: int,
    end_sec: int,
) -> int:
    """Pick the most stable frame (lowest visual diff) in the last 30% of the segment."""
    search_start = start_sec + int(0.7 * (end_sec - start_sec))
    candidates = [t for t in range(search_start, end_sec + 1) if t in diffs]
    if not candidates:
        return end_sec
    return min(candidates, key=lambda t: diffs.get(t, 999.0))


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
    Default modular slide segmenter (mock baseline).
    Generates time-partitioned segments with synthetic placeholder keyframe images.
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


class PySceneDetectVisualSegmenter(BaseVisualSegmenter):
    """
    Production visual slide segmenter powered by PySceneDetect (ndhuy module).
    Uses ContentDetector to detect visual scene changes, grabs keyframes
    near the end of each segment (allowing slide animations to complete),
    and computes dHash64 perceptual fingerprints.
    """

    def __init__(
        self,
        threshold: Optional[float] = None,
        sample_fps: float = 2.0,
    ) -> None:
        self.threshold = float(threshold or os.getenv("SEGMENTER_THRESHOLD", "8.0"))
        self.sample_fps = sample_fps

    async def process(
        self,
        video_path: Path,
        keyframe_dir: Path,
        video_id: str,
        min_duration: float = 5.0,
        max_duration: float = 180.0,
        progress_callback: Optional[ProgressCallback] = None,
        cpu_threads: Optional[int] = None,
    ) -> List[SegmentRecord]:
        """progress_callback(done, total, unit, message) reports 0-100 %: scene detection
        is the first 80 %, keyframe extraction the rest. cpu_threads limits ffmpeg keyframe
        extraction (OpenCV decoding follows the process-wide limit set per job)."""
        try:
            from scenedetect import ContentDetector, SceneManager, open_video
        except ImportError as exc:
            raise ImportError(
                "scenedetect is required for PySceneDetectVisualSegmenter. "
                "Install with: pip install scenedetect[opencv]>=0.6.2"
            ) from exc

        keyframe_dir.mkdir(parents=True, exist_ok=True)
        video = open_video(str(video_path))
        fps = float(video.frame_rate)
        skip = max(0, int(round(fps / self.sample_fps)) - 1)
        min_scene_frames = max(1, int(min_duration * fps / (skip + 1)))

        manager = SceneManager()
        manager.add_detector(
            ContentDetector(threshold=self.threshold, min_scene_len=min_scene_frames)
        )
        def _get_sec(tc) -> float:
            sec = getattr(tc, "seconds", None)
            if isinstance(sec, (int, float)):
                return float(sec)
            get_sec = getattr(tc, "get_seconds", None)
            if callable(get_sec):
                return float(get_sec())
            return 0.0

        total_sec = _get_sec(video.duration)
        if progress_callback is None or total_sec <= 0:
            manager.detect_scenes(video, frame_skip=skip, show_progress=False)
        else:
            # Detect in chunks so progress can be reported; later calls continue from the
            # stream position, giving the same scene list as one call.
            chunk = max(10.0, total_sec / 50.0)
            t = 0.0
            while t < total_sec:
                t = min(total_sec, t + chunk)
                manager.detect_scenes(video, end_time=t, frame_skip=skip, show_progress=False)
                progress_callback(80.0 * t / total_sec, 100.0, "%", "Detecting slide changes")

        scene_list = manager.get_scene_list(start_in_scene=True)
        starts = [_get_sec(s) for s, _ in scene_list[1:]]
        duration = _get_sec(video.duration)

        bounds = [0.0] + starts + [duration]
        segments: List[SegmentRecord] = []

        seg_index = 1
        for n in range(len(bounds) - 1):
            start_t = round(bounds[n], 2)
            end_t = round(bounds[n + 1], 2)
            if end_t <= start_t:
                continue

            # Take keyframe 1s before the segment end so animations have settled
            kf_time = max(start_t, end_t - 1.0)
            kf_filename = f"seg_{seg_index:03d}.jpg"
            kf_path = keyframe_dir / kf_filename

            _grab_keyframe(video_path, kf_time, kf_path, threads=cpu_threads)
            h = dhash64(kf_path) if kf_path.exists() else f"hash_{video_id}_{seg_index:03d}"
            if progress_callback is not None:
                progress_callback(80.0 + 20.0 * (n + 1) / max(1, len(bounds) - 1), 100.0, "%", "Extracting keyframes")

            segments.append(
                SegmentRecord(
                    index=seg_index,
                    start_time=start_t,
                    end_time=end_t,
                    keyframe_path=str(kf_path),
                    keyframe_hash=h,
                )
            )
            seg_index += 1

        if not segments and duration > 0.0:
            # Single segment fallback
            kf_filename = f"seg_001.jpg"
            kf_path = keyframe_dir / kf_filename
            _grab_keyframe(video_path, max(0.0, duration - 1.0), kf_path)
            h = dhash64(kf_path) if kf_path.exists() else f"hash_{video_id}_001"
            segments.append(
                SegmentRecord(
                    index=1,
                    start_time=0.0,
                    end_time=round(duration, 2),
                    keyframe_path=str(kf_path),
                    keyframe_hash=h,
                )
            )

        return segments


class PHashVisualSegmenter(BaseVisualSegmenter):
    """
    Alternative visual slide segmenter using manual perceptual hashing (pHash).
    Detects slide transitions via pHash Hamming distance on 1-fps sampled frames.
    Visual-only: does NOT use ASR pauses for boundary detection.
    """

    def __init__(
        self,
        hard_threshold: float = 15.0,
        min_duration: float = 10.0,
        max_duration: float = 120.0,
    ) -> None:
        self.hard_threshold = hard_threshold
        self.min_duration = min_duration
        self.max_duration = max_duration

    async def process(
        self,
        video_path: Path,
        keyframe_dir: Path,
        video_id: str,
        min_duration: float = 5.0,
        max_duration: float = 180.0,
    ) -> List[SegmentRecord]:
        import cv2

        keyframe_dir.mkdir(parents=True, exist_ok=True)
        effective_min = max(min_duration, self.min_duration)
        effective_max = min(max_duration, self.max_duration)

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise FileNotFoundError(f"Cannot open video: {video_path}")

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        step = max(1, round(fps))  # sample ~1 fps

        hashes: Dict[int, str] = {}
        frames_bgr: Dict[int, np.ndarray] = {}
        diffs: Dict[int, float] = {}

        frame_idx = 0
        while True:
            ok = cap.grab()
            if not ok:
                break
            if frame_idx % step == 0:
                ok, frame = cap.retrieve()
                if ok:
                    sec = int(round(frame_idx / fps))
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    h = _phash_hex(gray)
                    hashes[sec] = h
                    frames_bgr[sec] = frame
                    if sec > 0 and (sec - 1) in hashes:
                        diffs[sec] = float(_hamming(h, hashes[sec - 1]))
            frame_idx += 1
        cap.release()

        if not hashes:
            return []

        sorted_secs = sorted(hashes.keys())
        last_sec = sorted_secs[-1]

        segments: List[SegmentRecord] = []
        seg_start = float(sorted_secs[0])
        seg_index = 1

        for sec in sorted_secs[1:]:
            duration = sec - seg_start
            delta = diffs.get(sec, 0.0)

            is_hard_cut = delta >= self.hard_threshold
            is_stable_soft_cut = delta <= 1.0 and duration >= effective_min
            is_forced = duration >= effective_max

            if is_hard_cut or is_stable_soft_cut or is_forced:
                kf_sec = _select_keyframe_index(diffs, int(seg_start), sec)
                kf_frame = frames_bgr.get(kf_sec)
                if kf_frame is None:
                    kf_frame = frames_bgr.get(sec, frames_bgr.get(int(seg_start)))

                kf_filename = f"seg_{seg_index:03d}.jpg"
                kf_path = keyframe_dir / kf_filename
                if kf_frame is not None:
                    cv2.imwrite(str(kf_path), kf_frame)

                segments.append(
                    SegmentRecord(
                        index=seg_index,
                        start_time=round(float(seg_start), 2),
                        end_time=round(float(sec), 2),
                        keyframe_path=str(kf_path),
                        keyframe_hash=hashes.get(kf_sec, ""),
                    )
                )
                seg_index += 1
                seg_start = float(sec)

        # Final segment if remaining content exists
        if seg_start < last_sec:
            kf_sec = _select_keyframe_index(diffs, int(seg_start), last_sec)
            kf_frame = frames_bgr.get(kf_sec, frames_bgr.get(int(last_sec)))
            kf_filename = f"seg_{seg_index:03d}.jpg"
            kf_path = keyframe_dir / kf_filename
            if kf_frame is not None:
                cv2.imwrite(str(kf_path), kf_frame)

            segments.append(
                SegmentRecord(
                    index=seg_index,
                    start_time=round(float(seg_start), 2),
                    end_time=round(float(last_sec), 2),
                    keyframe_path=str(kf_path),
                    keyframe_hash=hashes.get(kf_sec, ""),
                )
            )

        if not segments and sorted_secs:
            # Single-segment video fallback
            kf_sec = sorted_secs[0]
            kf_frame = frames_bgr.get(kf_sec)
            kf_filename = f"seg_{seg_index:03d}.jpg"
            kf_path = keyframe_dir / kf_filename
            if kf_frame is not None:
                cv2.imwrite(str(kf_path), kf_frame)
            segments.append(
                SegmentRecord(
                    index=1,
                    start_time=0.0,
                    end_time=max(0.1, float(last_sec)),
                    keyframe_path=str(kf_path),
                    keyframe_hash=hashes.get(kf_sec, ""),
                )
            )

        return segments
