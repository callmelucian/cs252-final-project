"""
CPU profiling and FPS benchmark for M1 Segmenter and M3 OCR.

Measures wall-clock latency and effective FPS on a real lecture video (or a folder
of slide images), without modifying the application database.

Usage (from repo root or inside the backend Docker container):
    python backend/scripts/profile_ingestion.py --video path/to/lecture.mp4
    python backend/scripts/profile_ingestion.py --video path/to/lecture.mp4 --segmenter both --run-ocr
    python backend/scripts/profile_ingestion.py --keyframes-dir path/to/slides --run-ocr
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from app.core.hardware import apply_process_wide, thread_budget  # noqa: E402
from app.pipeline.ingestion.ocr import PPStructureV3OCREngine  # noqa: E402
from app.pipeline.ingestion.segmenter import (  # noqa: E402
    FastVisualSegmenter,
    PySceneDetectVisualSegmenter,
    _probe_video,
    dhash64,
)
from app.pipeline.orchestrator import plan_ocr_reuse  # noqa: E402


async def _profile_segmenter(
    backend: str, video_path: Path, out_dir: Path, cpu_threads: int
) -> Dict[str, Any]:
    fps, duration = _probe_video(video_path)
    total_frames = int(round(fps * duration))
    if backend == "fast":
        seg = FastVisualSegmenter()
    elif backend == "pyscenedetect":
        seg = PySceneDetectVisualSegmenter()
    else:
        raise ValueError(f"Unknown segmenter backend: {backend}")

    kf_dir = out_dir / f"keyframes_{backend}"
    t0 = time.perf_counter()
    segments = await seg.process(
        video_path=video_path,
        keyframe_dir=kf_dir,
        video_id=f"prof_{backend}",
        cpu_threads=cpu_threads,
    )
    elapsed = time.perf_counter() - t0
    eff_fps = (total_frames / elapsed) if elapsed > 0 and total_frames > 0 else 0.0
    return {
        "backend": backend,
        "video_duration_s": round(duration, 2),
        "video_fps": round(fps, 2),
        "total_frames": total_frames,
        "segments": len(segments),
        "wall_seconds": round(elapsed, 3),
        "effective_fps": round(eff_fps, 2),
        "realtime_factor": round(duration / elapsed, 2) if elapsed > 0 and duration > 0 else 0.0,
        "segment_records": segments,
    }


async def _profile_ocr(
    keyframes: List[Path],
    hashes: List[Optional[str]],
    cpu_threads: int,
) -> Dict[str, Any]:
    reuse_plan = plan_ocr_reuse(hashes)
    reused = sum(1 for src in reuse_plan if src is not None)
    ocr = PPStructureV3OCREngine(device="cpu")

    # Separate model download/load + oneDNN warmup from per-slide inference timings.
    t_load0 = time.perf_counter()
    if keyframes:
        await ocr.process(keyframe_image=keyframes[0], slide_index=1, cpu_threads=cpu_threads)
    load_warmup_s = time.perf_counter() - t_load0

    # Clear singleton caches so slide 1..N are all timed cleanly for inference.
    from app.pipeline.ingestion.ocr import _PPStructureV3Singleton
    _PPStructureV3Singleton._cache.clear()
    _PPStructureV3Singleton._prev_slides.clear()

    per_slide_s: List[float] = []
    t_total_start = time.perf_counter()
    for idx, kf in enumerate(keyframes):
        if reuse_plan[idx] is not None:
            continue
        t0 = time.perf_counter()
        await ocr.process(keyframe_image=kf, slide_index=idx + 1, cpu_threads=cpu_threads)
        per_slide_s.append(time.perf_counter() - t0)
    total_elapsed = time.perf_counter() - t_total_start

    sorted_t = sorted(per_slide_s)
    p50 = statistics.median(sorted_t) if sorted_t else 0.0
    p95 = sorted_t[min(len(sorted_t) - 1, int(0.95 * len(sorted_t)))] if sorted_t else 0.0
    return {
        "slides_total": len(keyframes),
        "slides_reused": reused,
        "unique_ocr_calls": len(per_slide_s),
        "load_warmup_seconds": round(load_warmup_s, 3),
        "wall_seconds": round(total_elapsed, 3),
        "p50_seconds_per_call": round(p50, 3),
        "p95_seconds_per_call": round(p95, 3),
        "effective_fps": round(len(keyframes) / total_elapsed, 3) if total_elapsed > 0 else 0.0,
        "raw_call_fps": round(len(per_slide_s) / total_elapsed, 3) if total_elapsed > 0 else 0.0,
    }


async def run_profile(args: argparse.Namespace) -> Dict[str, Any]:
    budget = thread_budget(args.effort)
    apply_process_wide(budget)
    print(f"[Hardware] {budget.describe()}")

    report: Dict[str, Any] = {"hardware": budget.as_dict(), "segmenter": [], "ocr": None}
    keyframes: List[Path] = []
    hashes: List[Optional[str]] = []

    with tempfile.TemporaryDirectory(prefix="prof_ingest_") as tmp:
        out_dir = Path(tmp)
        if args.video:
            video_path = Path(args.video)
            backends = ["fast", "pyscenedetect"] if args.segmenter == "both" else [args.segmenter]
            for b in backends:
                res = await _profile_segmenter(b, video_path, out_dir, cpu_threads=budget.video)
                recs = res.pop("segment_records")
                report["segmenter"].append(res)
                print(
                    f"[Segmenter:{b}] {res['segments']} slides in {res['wall_seconds']}s "
                    f"({res['effective_fps']} video-FPS, {res['realtime_factor']}x realtime)"
                )
                if b == backends[0]:
                    keyframes = [Path(r.keyframe_path) for r in recs if Path(r.keyframe_path).exists()]
                    hashes = [r.keyframe_hash for r in recs]

        if args.keyframes_dir:
            kf_dir = Path(args.keyframes_dir)
            keyframes = sorted(
                p for p in kf_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
            )
            hashes = [dhash64(p) for p in keyframes]

        if args.run_ocr and keyframes:
            os.environ.setdefault("OCR_DEVICE", "cpu")
            ocr_res = await _profile_ocr(keyframes, hashes, cpu_threads=budget.ocr)
            report["ocr"] = ocr_res
            print(
                f"[OCR] {ocr_res['slides_total']} slides ({ocr_res['slides_reused']} reused, "
                f"{ocr_res['unique_ocr_calls']} calls) in {ocr_res['wall_seconds']}s "
                f"(load+warmup={ocr_res['load_warmup_seconds']}s) | "
                f"p50={ocr_res['p50_seconds_per_call']}s p95={ocr_res['p95_seconds_per_call']}s | "
                f"effective={ocr_res['effective_fps']} FPS"
            )

    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"[Saved] {args.out}")
    return report


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", help="Path to a lecture video file")
    ap.add_argument("--keyframes-dir", help="Path to an existing directory of keyframe images")
    ap.add_argument("--segmenter", default="fast", choices=("fast", "pyscenedetect", "both"))
    ap.add_argument("--run-ocr", action="store_true", help="Also benchmark PPStructureV3 OCR on keyframes")
    ap.add_argument("--effort", default="balanced", choices=("low", "balanced", "high", "max"))
    ap.add_argument("--out", help="Optional JSON output path")
    args = ap.parse_args(argv)
    if not args.video and not args.keyframes_dir:
        ap.error("Provide --video and/or --keyframes-dir")
    asyncio.run(run_profile(args))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
