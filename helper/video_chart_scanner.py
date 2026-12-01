"""Video frame extractor and chart-presence scanner with switchable strategies & scene-change gating.

Supports switching cleanly between detection strategies:
  - 'pp-doclayout': Strategy 1 (PaddlePaddle/PP-DocLayoutV3_safetensors)
  - 'two-stage':    Strategy 2 (DocLayNet/COCO region proposal + TinyCLIP chart verifier)
  - 'doclaynet':    YOLOv8n DocLayNet (Picture/Table only, no heuristic)
  - 'yolo':         Legacy YOLOv8n + heuristic
  - 'both':         Run both 'pp-doclayout' and 'two-stage' into separate subfolders

Implements Scene-Change Gating:
  - Unchanged frames copy the previous frame's detection result instead of re-running inference.
  - Explicitly reports BOTH the true model inference FPS on unique (different) frames
    and the overall scene-gated end-to-end throughput.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np
import torch

# Ensure chart_processor is importable when running directly
REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "chart_processor" / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from chart_processor.config.settings import PipelineSettings
from chart_processor.core.image_ops import annotate_detections
from chart_processor.modules.detector import create_detector
from chart_processor.schemas.detection import SlideLayoutResult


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


def _is_frame_different(
    frame_bgr: np.ndarray,
    last_small_gray: Optional[np.ndarray],
    diff_mad: float,
    diff_pixels: float,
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


def scan_video_with_strategy(
    video_path: Path,
    strategy: str,
    interval: float = 2.0,
    skip: Optional[int] = None,
    output_dir: Optional[Path] = None,
    save_frames: bool = True,
    scene_gate: bool = True,
    diff_mad: float = 0.008,
    diff_pixels: float = 0.015,
) -> Tuple[Path, Path]:
    if not video_path.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    if skip is not None:
        if skip < 0:
            raise ValueError("skip must be >= 0")
        step = skip + 1
        sampling_desc = f"skip={skip} frames (step={step})"
    else:
        if interval <= 0:
            raise ValueError("interval must be > 0")
        step = max(1, int(round(fps * interval)))
        sampling_desc = f"interval={interval:.2f}s (step={step} frames @ {fps:.2f} FPS)"

    if output_dir is None:
        output_dir = Path(__file__).resolve().parent / "output" / video_path.stem / strategy
    yes_dir = output_dir / "yes"
    no_dir = output_dir / "no"
    output_dir.mkdir(parents=True, exist_ok=True)
    if save_frames:
        for d in (yes_dir, no_dir):
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True, exist_ok=True)

    settings = PipelineSettings.load_from_yaml()
    device = "cuda" if (settings.hardware.device == "cuda" and torch.cuda.is_available()) else "cpu"

    detector = create_detector(
        detector_model=strategy,
        device=device,
        conf_threshold=settings.thresholds.det_conf,
        target_classes=settings.thresholds.target_classes,
        max_detection_size=settings.resolution.detection_max_size,
    )
    if hasattr(detector, "_load_model"):
        detector._load_model()

    # Tuple: (fname, fnum, ts_str, top_conf, bboxes, source_tag)
    yes_entries: List[Tuple[str, int, str, float, str, str]] = []
    # Tuple: (fname, fnum, ts_str, source_tag)
    no_entries: List[Tuple[str, int, str, str]] = []

    frame_idx_0 = 0
    sampled_count = 0
    unique_eval_count = 0
    cached_copy_count = 0
    unique_detect_time = 0.0

    last_small_gray: Optional[np.ndarray] = None
    last_result: Optional[SlideLayoutResult] = None

    t_wall_start = time.perf_counter()
    t_cpu_start = time.process_time()

    try:
        while True:
            if frame_idx_0 % step == 0:
                ret, frame = cap.read()
                if not ret:
                    break

                frame_num_1 = frame_idx_0 + 1
                pos_msec = cap.get(cv2.CAP_PROP_POS_MSEC)
                ts_sec = (pos_msec / 1000.0) if pos_msec > 0 else (frame_idx_0 / fps)
                ts_str = format_timestamp(ts_sec)
                frame_filename = f"frame_{frame_num_1:06d}.jpg"

                if scene_gate:
                    changed, small_gray, _, _ = _is_frame_different(
                        frame, last_small_gray, diff_mad=diff_mad, diff_pixels=diff_pixels
                    )
                else:
                    changed, small_gray = True, None

                if changed or last_result is None:
                    t0 = time.perf_counter()
                    result = detector.detect_layout(frame, slide_id=f"frame_{frame_num_1:06d}")
                    unique_detect_time += time.perf_counter() - t0
                    unique_eval_count += 1
                    last_small_gray = small_gray
                    last_result = result
                    source_tag = "INFER"
                else:
                    result = last_result
                    cached_copy_count += 1
                    source_tag = "CACHED"

                detections = result.detections
                if result.has_figure and detections:
                    top_conf = max(d.confidence for d in detections)
                    bbox_summary = "; ".join(
                        f"{d.label}[{d.bbox.x1:.2f},{d.bbox.y1:.2f},{d.bbox.x2:.2f},{d.bbox.y2:.2f}]"
                        for d in detections
                    )
                    yes_entries.append((frame_filename, frame_num_1, ts_str, top_conf, bbox_summary, source_tag))
                    if save_frames:
                        ann = annotate_detections(
                            frame,
                            [(d.bbox.as_tuple(), d.label, d.confidence) for d in detections],
                        )
                        cv2.imwrite(str(yes_dir / frame_filename), ann)
                else:
                    no_entries.append((frame_filename, frame_num_1, ts_str, source_tag))
                    if save_frames:
                        cv2.imwrite(str(no_dir / frame_filename), frame)

                sampled_count += 1
            else:
                if not cap.grab():
                    break

            frame_idx_0 += 1
    finally:
        cap.release()

    wall_total = time.perf_counter() - t_wall_start
    cpu_total = time.process_time() - t_cpu_start
    unique_fps = (unique_eval_count / unique_detect_time) if unique_detect_time > 0 else 0.0
    avg_unique_ms = (unique_detect_time * 1000.0 / unique_eval_count) if unique_eval_count > 0 else 0.0
    effective_wall_fps = (sampled_count / wall_total) if wall_total > 0 else 0.0
    cache_rate = (100.0 * cached_copy_count / sampled_count) if sampled_count > 0 else 0.0

    benchmark_lines = [
        f"- **Strategy:** `{strategy}` | **Device:** `{device}`",
        f"- **Sampling:** {sampling_desc} | **Total Sampled:** {sampled_count} (out of ~{total_frames} video frames @ {fps:.2f} FPS)",
        f"- **Scene-Change Gate:** {'ON' if scene_gate else 'OFF'} (`diff_mad={diff_mad}`, `diff_pixels={diff_pixels}`) -> **{unique_eval_count} different frames evaluated**, **{cached_copy_count} unchanged frames copied ({cache_rate:.1f}% cache hit)**",
        f"- **Different-Frame Model Benchmark (True Inference):** `{avg_unique_ms:.1f} ms/frame` (**{unique_fps:.2f} FPS** across {unique_eval_count} unique frames, `{unique_detect_time:.2f}s` total inference)",
        f"- **Overall End-to-End Stream Benchmark (With Scene-Change Cache + I/O):** `{wall_total:.2f}s` wall | `{cpu_total:.2f}s` CPU | **{effective_wall_fps:.2f} FPS** across {sampled_count} sampled frames",
    ]

    yes_path = output_dir / "yes.md"
    no_path = output_dir / "no.md"

    yes_lines = [
        f"# Frames With Charts — `{video_path.name}` (`{strategy}`)",
        "",
        *benchmark_lines,
        f"- **Matched Frames (`yes`):** {len(yes_entries)}",
        "",
        "| Frame File | Frame # | Timestamp | Source | Confidence | Detected Regions (x1,y1,x2,y2) |",
        "| :--- | ---: | :--- | :--- | ---: | :--- |",
    ]
    for fname, fnum, ts, conf, bboxes, src in yes_entries:
        yes_lines.append(f"| `{fname}` | {fnum} | {ts} | {src} | {conf:.2f} | `{bboxes}` |")
    yes_path.write_text("\n".join(yes_lines) + "\n", encoding="utf-8")

    no_lines = [
        f"# Frames Without Charts — `{video_path.name}` (`{strategy}`)",
        "",
        *benchmark_lines,
        f"- **Matched Frames (`no`):** {len(no_entries)}",
        "",
        "| Frame File | Frame # | Timestamp | Source |",
        "| :--- | ---: | :--- | :--- |",
    ]
    for fname, fnum, ts, src in no_entries:
        no_lines.append(f"| `{fname}` | {fnum} | {ts} | {src} |")
    no_path.write_text("\n".join(no_lines) + "\n", encoding="utf-8")

    print(
        f"[{strategy}] sampled={sampled_count} (unique={unique_eval_count}, cached={cached_copy_count} [{cache_rate:.1f}%]) | "
        f"yes={len(yes_entries)} | no={len(no_entries)} | "
        f"diff_frame_model={avg_unique_ms:.1f}ms ({unique_fps:.2f} FPS) | "
        f"wall={wall_total:.2f}s (cpu={cpu_total:.2f}s, effective={effective_wall_fps:.2f} FPS) | device={device}"
    )
    print(f"  Written: {yes_path}")
    print(f"  Written: {no_path}")
    return yes_path, no_path


def main():
    parser = argparse.ArgumentParser(description="Extract video frames and test chart detection strategies.")
    parser.add_argument("--video", "-v", type=Path, required=True, help="Path to input video file.")
    parser.add_argument(
        "--strategy",
        "-m",
        type=str,
        default="two-stage",
        choices=["pp-doclayout", "two-stage", "both", "doclaynet", "yolo"],
        help="Detection strategy to run (default: 'two-stage'; 'both' runs pp-doclayout and two-stage).",
    )
    parser.add_argument("--interval", "-t", type=float, default=2.0, help="Seconds between sampled frames (default: 2.0s).")
    parser.add_argument("--skip", "-s", type=int, default=None, help="Optional: override --interval with fixed frame skip count.")
    parser.add_argument("--output", "-o", type=Path, default=None, help="Custom output directory (only used when running a single strategy).")
    parser.add_argument("--no-save-frames", action="store_true", help="Do not write sampled .jpg frames to disk.")
    parser.add_argument("--no-scene-gate", action="store_true", help="Disable scene-change gating and run inference on every sampled frame.")
    parser.add_argument("--diff-mad", type=float, default=0.008, help="Grayscale normalized MAD threshold for scene change (default: 0.008).")
    parser.add_argument("--diff-pixels", type=float, default=0.015, help="Changed-pixel fraction threshold for scene change (default: 0.015).")
    args = parser.parse_args()

    strategies = ["pp-doclayout", "two-stage"] if args.strategy == "both" else [args.strategy]
    for strat in strategies:
        out_dir = args.output if (args.output is not None and len(strategies) == 1) else None
        scan_video_with_strategy(
            video_path=args.video,
            strategy=strat,
            interval=args.interval,
            skip=args.skip,
            output_dir=out_dir,
            save_frames=not args.no_save_frames,
            scene_gate=not args.no_scene_gate,
            diff_mad=args.diff_mad,
            diff_pixels=args.diff_pixels,
        )


if __name__ == "__main__":
    main()
