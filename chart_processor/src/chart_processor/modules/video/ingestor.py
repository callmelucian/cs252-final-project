"""Fast video frame ingestion (FFmpeg pipe with OpenCV fallback) and scene-change gating."""

from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Iterator, Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def format_timestamp(seconds: float) -> str:
    """Format seconds into HH:MM:SS.mmm."""
    total_ms = int(round(seconds * 1000))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def is_frame_different(
    frame_bgr: np.ndarray,
    last_small_gray: Optional[np.ndarray],
    diff_mad: float = 0.008,
    diff_pixels: float = 0.015,
) -> Tuple[bool, np.ndarray, float, float]:
    """Check if frame changed enough vs. last evaluated frame to warrant inference."""
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (160, 90), interpolation=cv2.INTER_AREA)
    if last_small_gray is None:
        return True, small, 1.0, 1.0

    abs_diff = np.abs(small.astype(np.int16) - last_small_gray.astype(np.int16))
    mad = float(np.mean(abs_diff)) / 255.0
    pct_changed = float(np.mean(abs_diff > 12))
    changed = (mad >= diff_mad) or (pct_changed >= diff_pixels)
    return changed, small, mad, pct_changed


def probe_video_metadata(video_path: Path) -> Tuple[int, int, float, int]:
    """Return (width, height, fps, total_frames) for a video file."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video: {video_path}")
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    return width, height, fps, total_frames


def iter_sampled_video_frames(
    video_path: Path,
    interval_sec: float = 2.0,
    prefer_ffmpeg: bool = True,
) -> Iterator[Tuple[int, float, np.ndarray]]:
    """Yield (approx_1based_frame_num, timestamp_sec, bgr_frame) at fixed time intervals.

    Uses FFmpeg rawvideo pipe when available (~97 FPS extraction on CPU) and
    automatically falls back to OpenCV `cap.grab()` otherwise.
    """
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")
    if interval_sec <= 0:
        raise ValueError("interval_sec must be > 0")

    width, height, fps, _ = probe_video_metadata(video_path)
    step = max(1, int(round(fps * interval_sec)))

    ffmpeg_bin = shutil.which("ffmpeg") if prefer_ffmpeg else None
    if ffmpeg_bin and width > 0 and height > 0:
        sample_rate = 1.0 / interval_sec
        cmd = [
            ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(video_path),
            "-vf",
            f"fps={sample_rate:.6f}",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "pipe:1",
        ]
        frame_bytes = width * height * 3
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        sample_idx = 0
        try:
            assert proc.stdout is not None
            while True:
                raw = proc.stdout.read(frame_bytes)
                if len(raw) < frame_bytes:
                    break
                frame = np.frombuffer(raw, dtype=np.uint8).reshape((height, width, 3)).copy()
                # Match ffmpeg fps filter timestamp midpoint / sample index
                ts_sec = sample_idx * interval_sec
                frame_num_1 = int(round(ts_sec * fps)) + 1
                yield frame_num_1, ts_sec, frame
                sample_idx += 1
        finally:
            if proc.stdout:
                proc.stdout.close()
            proc.wait()
        return

    # OpenCV fallback
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video: {video_path}")
    frame_idx_0 = 0
    try:
        while True:
            if frame_idx_0 % step == 0:
                ret, frame = cap.read()
                if not ret:
                    break
                pos_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
                ts_sec = (pos_msec / 1000.0) if pos_msec > 0 else (frame_idx_0 / fps)
                yield frame_idx_0 + 1, ts_sec, frame
            else:
                if not cap.grab():
                    break
            frame_idx_0 += 1
    finally:
        cap.release()
