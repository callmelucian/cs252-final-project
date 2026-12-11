"""Thin wrapper around ChartProcessingPipeline for video frame scanning & debug verification."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "chart_processor" / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from chart_processor.config.settings import PipelineSettings
from chart_processor.pipeline import ChartProcessingPipeline


def main():
    parser = argparse.ArgumentParser(description="Run ChartProcessingPipeline on a video file.")
    parser.add_argument("--video", "-v", type=Path, required=True, help="Path to input video file.")
    parser.add_argument("--strategy", "-m", type=str, default="two-stage", help="Detector strategy.")
    parser.add_argument("--interval", "-t", type=float, default=2.0, help="Seconds between sampled frames.")
    parser.add_argument("--device", type=str, default="cpu", help="Device: cpu, cuda, or auto.")
    parser.add_argument("--no-verify", action="store_true", help="Disable SigLIP-2 segment verifier.")
    parser.add_argument("--extract", action="store_true", help="Run chart extraction on verified segments.")
    parser.add_argument("--extractor", type=str, default="native-ocr", help="Extractor backend: native-ocr, winocr, onnxtr, smol-vlm, deplot, qwen2-vl.")
    parser.add_argument("--no-scene-gate", action="store_true", help="Disable scene-change gating.")
    parser.add_argument("--no-debug", action="store_true", help="Disable debug image/markdown outputs.")
    parser.add_argument("--output", "-o", type=Path, default=None, help="Output directory (defaults to helper/output).")
    args = parser.parse_args()

    out_dir = (args.output or (Path(__file__).resolve().parent / "output")).resolve()
    settings = PipelineSettings.load_from_yaml()
    settings.hardware.device = args.device
    settings.models.detector_model = args.strategy
    settings.models.extractor_model = args.extractor
    settings.models.verify_segments = not args.no_verify
    settings.sampling.sample_interval_sec = args.interval
    settings.paths.output_dir = str(out_dir)
    settings.paths.save_crops = False
    settings.paths.debug = not args.no_debug
    settings.paths.debug_dir = str(out_dir)

    pipe = ChartProcessingPipeline(settings=settings)
    summary = pipe.process_video_file(
        video_path=args.video,
        interval_sec=args.interval,
        scene_gate=not args.no_scene_gate,
        run_extractor=args.extract,
    )
    print(
        f"[{summary['strategy']} | ext={summary['extractor_model']}] sampled={summary['sampled_frames']} "
        f"(unique={summary['unique_frames_evaluated']}, cached={summary['cached_frames']} [{summary['cache_hit_pct']}%]) | "
        f"verified_segs={summary['verified_segments_count']} (rejected={summary['rejected_segments']}) | "
        f"yes={summary['yes_frames']} | no={summary['no_frames']} | "
        f"YOLO={summary['stage1_yolo_ms_per_frame']:.1f}ms ({summary['stage1_yolo_fps']:.2f} FPS) | "
        f"TinyCLIP={summary['stage2_tinyclip_ms_per_call']:.1f}ms ({summary['stage2_tinyclip_fps']:.2f} FPS, {summary['stage2_tinyclip_calls']} calls) | "
        f"SigLIP2={summary['verifier_ms_per_segment']:.1f}ms ({summary['verifier_fps']:.2f} FPS, {summary['verifier_calls']} segs) | "
        f"Extractor={summary['extractor_ms_per_segment']:.1f}ms ({summary['extractor_fps']:.2f} FPS, {summary['extractor_calls']} segs, {summary['extractor_time_sec']:.2f}s) | "
        f"wall={summary['wall_time_sec']:.2f}s (cpu={summary['cpu_time_sec']:.2f}s, effective={summary['effective_stream_fps']:.2f} FPS) | "
        f"device={summary['device']}"
    )


if __name__ == "__main__":
    main()
