"""
Abstract base class and implementations for Module 1: Visual Slide Segmenter & Keyframe Extractor.
Includes DefaultVisualSegmenter (mock baseline), PySceneDetectVisualSegmenter (ndhuy module),
and PHashVisualSegmenter (pHash visual fallback).
"""
from __future__ import annotations

import logging
import math
import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Tuple, Union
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


def dhash64_gray(gray: np.ndarray) -> str:
    """Compute a 64-bit difference hash (16 hex chars) from an in-memory grayscale image."""
    import cv2

    if gray is None or gray.size == 0:
        return "0" * 16
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def dhash64(img_path: Union[str, Path]) -> str:
    """
    64-bit difference hash as 16 hex chars (from ndhuy's pipeline).
    Resizes grayscale image to 9x8 and compares adjacent horizontal pixels.
    """
    import cv2
    img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return "0" * 16
    return dhash64_gray(img)


def _enforce_max_duration(bounds: List[float], max_duration: float) -> List[float]:
    """Split any segment interval longer than max_duration into equal chunks."""
    if max_duration <= 0 or len(bounds) < 2:
        return bounds
    out = [bounds[0]]
    for end in bounds[1:]:
        start = out[-1]
        span = end - start
        if span > max_duration:
            parts = max(2, math.ceil(span / max_duration))
            step = span / parts
            for k in range(1, parts):
                out.append(round(start + k * step, 2))
        out.append(end)
    return out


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
        # ContentDetector compares min_scene_len against raw video frame_num, not sampled count.
        min_scene_frames = max(1, int(round(min_duration * fps)))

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

        bounds = _enforce_max_duration([0.0] + starts + [duration], max_duration)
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


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _probe_video(video_path: Path) -> Tuple[float, float]:
    """Return (fps, duration_sec) using OpenCV header metadata."""
    import cv2

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video: {video_path}")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if fps <= 0.0:
            fps = 25.0
        frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        duration = frame_count / fps if frame_count > 0.0 else 0.0
        return fps, duration
    finally:
        cap.release()


def _grid_diff(
    prev_gray: np.ndarray,
    cur_gray: np.ndarray,
    grid_rows: int = 4,
    grid_cols: int = 4,
    percentile: float = 65.0,
) -> Tuple[float, float]:
    """
    Compute (grid_percentile_mad, global_mad) between two grayscale frames.
    Using a spatial grid percentile suppresses small localized motion (e.g. a
    presenter webcam corner or cursor) while staying sensitive to slide cuts.
    """
    diff = np.abs(cur_gray.astype(np.int16) - prev_gray.astype(np.int16))
    global_mad = float(diff.mean())
    h, w = diff.shape
    ch = h // grid_rows
    cw = w // grid_cols
    if ch <= 0 or cw <= 0:
        return global_mad, global_mad
    cropped = diff[: ch * grid_rows, : cw * grid_cols]
    cell_means = cropped.reshape(grid_rows, ch, grid_cols, cw).mean(axis=(1, 3))
    return float(np.percentile(cell_means, percentile)), global_mad


def _stream_lowres_frames_ffmpeg(
    video_path: Path,
    sample_fps: float,
    width: int,
    height: int,
    threads: Optional[int] = None,
    fast_decode: bool = True,
) -> Iterator[Tuple[float, np.ndarray]]:
    """Stream downscaled grayscale frames from one multi-threaded ffmpeg pipe."""
    ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not ffmpeg:
        return
    cmd = [ffmpeg, "-loglevel", "error"]
    if threads:
        cmd.extend(["-threads", str(threads)])
    if fast_decode:
        cmd.extend(["-skip_loop_filter", "all", "-flags2", "fast"])
    cmd.extend([
        "-i", str(video_path),
        "-vf", f"fps={sample_fps:.4f},scale={width}:{height}:flags=fast_bilinear,format=gray",
        "-f", "rawvideo",
        "pipe:1",
    ])
    frame_bytes = width * height
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdout is not None
    idx = 0
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            gray = np.frombuffer(buf, dtype=np.uint8).reshape((height, width))
            yield idx / sample_fps, gray
            idx += 1
    finally:
        proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()
        rc = proc.wait()
        if rc != 0 and idx == 0:
            raise RuntimeError(f"ffmpeg stream decode exited with code {rc}")


def _stream_lowres_frames_opencv(
    video_path: Path,
    sample_fps: float,
    width: int,
    height: int,
) -> Iterator[Tuple[float, np.ndarray]]:
    """Fallback low-res grayscale frame stream via OpenCV grab/retrieve."""
    import cv2

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise FileNotFoundError(f"Cannot open video: {video_path}")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0) or 25.0
        step = max(1, int(round(fps / max(0.1, sample_fps))))
        frame_idx = 0
        while cap.grab():
            if frame_idx % step == 0:
                ok, frame = cap.retrieve()
                if ok and frame is not None:
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    small = cv2.resize(gray, (width, height), interpolation=cv2.INTER_AREA)
                    yield frame_idx / fps, small
            frame_idx += 1
    finally:
        cap.release()


def _pick_stable_keyframe_time(
    samples: List[Tuple[float, float]],
    start_t: float,
    end_t: float,
) -> float:
    """
    Pick the lowest-diff (most settled) timestamp in the trailing half of [start_t, end_t],
    staying slightly before end_t to avoid fade-out transitions.
    """
    span = end_t - start_t
    win_start = start_t + 0.5 * span
    win_end = max(win_start, end_t - 0.25)
    candidates = [(t, d) for t, d in samples if win_start <= t <= win_end]
    if not candidates:
        candidates = [(t, d) for t, d in samples if start_t <= t <= end_t]
    if not candidates:
        return max(start_t, end_t - 1.0)
    return min(candidates, key=lambda td: td[1])[0]


def _extract_keyframes_batch(
    video_path: Path,
    targets: List[Tuple[float, Path]],
    fps: float,
    threads: Optional[int] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> List[str]:
    """
    Extract keyframes at all target timestamps in a single video-open session
    and compute dHash64 directly from the decoded frame in memory.
    """
    import cv2

    hashes: List[str] = [""] * len(targets)
    total = max(1, len(targets))

    def _save_and_hash(idx: int, bgr: np.ndarray, out_path: Path) -> None:
        cv2.imwrite(str(out_path), bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        hashes[idx] = dhash64_gray(gray)

    # Prefer PyAV (single container open + accurate timestamp seek) when available.
    try:
        import av  # type: ignore

        container = av.open(str(video_path))
        try:
            stream = container.streams.video[0]
            if threads:
                stream.thread_count = threads
            time_base = float(stream.time_base)
            for idx, (kf_time, out_path) in enumerate(targets):
                target_pts = max(0, int(round(max(0.0, kf_time - 0.05) / time_base)))
                container.seek(target_pts, stream=stream)
                chosen = None
                for frame in container.decode(stream):
                    t_cur = float(frame.pts * time_base) if frame.pts is not None else kf_time
                    chosen = frame
                    if t_cur >= kf_time:
                        break
                if chosen is not None:
                    _save_and_hash(idx, chosen.to_ndarray(format="bgr24"), out_path)
                if progress_callback is not None:
                    progress_callback(80.0 + 20.0 * (idx + 1) / total, 100.0, "%", "Extracting keyframes")
        finally:
            container.close()
    except Exception:
        # OpenCV single-handle fallback (still avoids spawning ffmpeg per slide).
        cap = cv2.VideoCapture(str(video_path))
        try:
            if cap.isOpened():
                for idx, (kf_time, out_path) in enumerate(targets):
                    cap.set(cv2.CAP_PROP_POS_MSEC, kf_time * 1000.0)
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        cap.set(cv2.CAP_PROP_POS_FRAMES, int(round(kf_time * fps)))
                        ok, frame = cap.read()
                    if ok and frame is not None:
                        _save_and_hash(idx, frame, out_path)
                    if progress_callback is not None:
                        progress_callback(80.0 + 20.0 * (idx + 1) / total, 100.0, "%", "Extracting keyframes")
        finally:
            cap.release()

    # Last-resort per-frame fallback for any missing target.
    for idx, (kf_time, out_path) in enumerate(targets):
        if not hashes[idx]:
            if _grab_keyframe(video_path, kf_time, out_path, threads=threads) and out_path.exists():
                hashes[idx] = dhash64(out_path)
            if progress_callback is not None:
                progress_callback(80.0 + 20.0 * (idx + 1) / total, 100.0, "%", "Extracting keyframes")

    return hashes


class FastVisualSegmenter(BaseVisualSegmenter):
    """
    High-speed CPU slide segmenter using 1-pass low-res grayscale decoding (ffmpeg pipe
    with OpenCV fallback), 4x4 spatial grid MAD (resistant to presenter webcam motion),
    stable keyframe timestamp selection, and single-open batch keyframe extraction.
    """

    def __init__(
        self,
        threshold: Optional[float] = None,
        sample_fps: Optional[float] = None,
        decode_width: int = 320,
        decode_height: int = 180,
    ) -> None:
        self.threshold = float(threshold if threshold is not None else _env_float("SEGMENTER_THRESHOLD", 8.0))
        self.sample_fps = float(sample_fps if sample_fps is not None else _env_float("SEGMENTER_SAMPLE_FPS", 2.0))
        self.decode_width = decode_width
        self.decode_height = decode_height

    def _iter_frames(
        self, video_path: Path, cpu_threads: Optional[int]
    ) -> Iterator[Tuple[float, np.ndarray]]:
        ffmpeg = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
        if ffmpeg:
            for fast_decode in (True, False):
                try:
                    yield from _stream_lowres_frames_ffmpeg(
                        video_path,
                        sample_fps=self.sample_fps,
                        width=self.decode_width,
                        height=self.decode_height,
                        threads=cpu_threads,
                        fast_decode=fast_decode,
                    )
                    return
                except Exception as exc:
                    logger.debug(f"ffmpeg stream decode (fast={fast_decode}) failed: {exc}")
        yield from _stream_lowres_frames_opencv(
            video_path,
            sample_fps=self.sample_fps,
            width=self.decode_width,
            height=self.decode_height,
        )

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
        keyframe_dir.mkdir(parents=True, exist_ok=True)
        fps, duration = _probe_video(video_path)

        cuts: List[float] = []
        samples: List[Tuple[float, float]] = []
        prev_gray: Optional[np.ndarray] = None
        last_cut_t = 0.0
        last_t = 0.0
        last_pct_reported = -2.0

        for t, gray in self._iter_frames(video_path, cpu_threads=cpu_threads):
            last_t = t
            if prev_gray is None:
                samples.append((t, 0.0))
                prev_gray = gray.copy()
                continue

            cell_pct, global_mad = _grid_diff(prev_gray, gray)
            diff_score = max(cell_pct, global_mad)
            samples.append((t, diff_score))

            if (t - last_cut_t) >= min_duration and (
                cell_pct >= self.threshold or global_mad >= self.threshold * 1.8
            ):
                cuts.append(round(t, 2))
                last_cut_t = t

            prev_gray = gray.copy()
            if progress_callback is not None and duration > 0.0:
                pct = min(80.0, 80.0 * t / duration)
                if pct - last_pct_reported >= 2.0:
                    progress_callback(pct, 100.0, "%", "Detecting slide changes")
                    last_pct_reported = pct

        total_duration = duration if duration > 0.0 else (last_t + 1.0 / max(0.1, self.sample_fps))
        if progress_callback is not None:
            progress_callback(80.0, 100.0, "%", "Detecting slide changes")

        bounds = _enforce_max_duration([0.0] + cuts + [total_duration], max_duration)
        intervals: List[Tuple[float, float]] = []
        for n in range(len(bounds) - 1):
            start_t = round(bounds[n], 2)
            end_t = round(bounds[n + 1], 2)
            if end_t > start_t:
                intervals.append((start_t, end_t))

        if not intervals and total_duration > 0.0:
            intervals.append((0.0, round(total_duration, 2)))

        targets: List[Tuple[float, Path]] = []
        for seg_idx, (start_t, end_t) in enumerate(intervals, start=1):
            kf_time = _pick_stable_keyframe_time(samples, start_t, end_t)
            targets.append((kf_time, keyframe_dir / f"seg_{seg_idx:03d}.jpg"))

        hashes = _extract_keyframes_batch(
            video_path,
            targets,
            fps=fps,
            threads=cpu_threads,
            progress_callback=progress_callback,
        )

        segments: List[SegmentRecord] = []
        for seg_idx, ((start_t, end_t), (_, kf_path), h) in enumerate(
            zip(intervals, targets, hashes), start=1
        ):
            segments.append(
                SegmentRecord(
                    index=seg_idx,
                    start_time=start_t,
                    end_time=end_t,
                    keyframe_path=str(kf_path),
                    keyframe_hash=h or f"hash_{video_id}_{seg_idx:03d}",
                )
            )

        return segments
