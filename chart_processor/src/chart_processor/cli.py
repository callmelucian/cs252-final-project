"""Command Line Interface for Chart Processor."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional
import typer
from rich.console import Console
from rich.table import Table

from chart_processor.config.settings import PipelineSettings
from chart_processor.pipeline import ChartProcessingPipeline

app = typer.Typer(
    name="chart-processor",
    help="Standalone Chart & Diagram Processing Pipeline for Lecture Video Navigation.",
    add_completion=False,
)
console = Console()


@app.command()
def process(
    input_path: Path = typer.Option(
        ...,
        "--input",
        "-i",
        help="Path to lecture slide image file or video file.",
        exists=True,
    ),
    output_dir: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Directory to write clean output JSON (defaults to chart_processor/output).",
    ),
    device: str = typer.Option(
        "cpu",
        "--device",
        help="Execution device: 'cpu' (project default), 'cuda', or 'auto'.",
    ),
    gpu_cap: float = typer.Option(
        0.70,
        "--gpu-cap",
        help="Hard VRAM allocation fraction ceiling when CUDA is enabled.",
    ),
    extractor_model: str = typer.Option(
        "native-ocr",
        "--extractor-model",
        help="Extractor backend: 'native-ocr', 'winocr', 'onnxtr', 'smol-vlm', 'deplot', or 'qwen2-vl'.",
    ),
    detector_model: str = typer.Option(
        "two-stage",
        "--detector-model",
        help="Layout detector strategy: 'two-stage', 'pp-doclayout', 'doclaynet', or 'yolo'.",
    ),
    verify_segments: bool = typer.Option(
        False,
        "--verify-segments/--no-verify-segments",
        help="Optional SigLIP-2 segment verifier (disabled by default).",
    ),
    interval: float = typer.Option(
        2.0,
        "--interval",
        "-t",
        help="Video sampling interval in seconds (default: 2.0s).",
    ),
    scene_gate: bool = typer.Option(
        True,
        "--scene-gate/--no-scene-gate",
        help="Skip detector inference on unchanged video frames and copy previous result.",
    ),
    run_extractor: bool = typer.Option(
        False,
        "--extract/--no-extract",
        help="Run Module 3 VLM extraction on verified video segments.",
    ),
    curator_method: str = typer.Option(
        "auto",
        "--curator-method",
        help="Frame curation method: 'auto', 'temporal-median', 'occlusion-score', or 'last-frame'.",
    ),
    detection_max_size: int = typer.Option(
        640,
        "--detection-max-size",
        help="Max dimension for full slide images sent to detector.",
    ),
    extraction_max_pixels: int = typer.Option(
        589824,
        "--extraction-max-pixels",
        help="Max total pixel budget (768x768) for cropped chart passed to VLM.",
    ),
    save_crops: bool = typer.Option(
        False,
        "--save-crops/--no-save-crops",
        help="Save cropped figure images to disk.",
    ),
    debug: bool = typer.Option(
        False,
        "--debug/--no-debug",
        help="Enable isolated debug module (writes yes/no frames, annotated images, and markdown reports).",
    ),
    debug_dir: Optional[Path] = typer.Option(
        None,
        "--debug-dir",
        help="Optional directory for debug outputs when --debug is enabled.",
    ),
    log_level: str = typer.Option(
        "INFO",
        "--log-level",
        help="Logging level: DEBUG, INFO, WARNING, ERROR.",
    ),
):
    """Process a lecture slide or video and extract verified chart segments."""
    logging.basicConfig(level=getattr(logging, log_level.upper(), logging.INFO))

    settings = PipelineSettings.load_from_yaml()
    settings.hardware.device = device
    settings.hardware.gpu_cap = gpu_cap
    settings.models.extractor_model = extractor_model
    settings.models.detector_model = detector_model
    settings.models.verify_segments = verify_segments
    settings.sampling.sample_interval_sec = interval
    settings.sampling.curator_method = curator_method
    settings.resolution.detection_max_size = detection_max_size
    settings.resolution.extraction_max_pixels = extraction_max_pixels
    if output_dir is not None:
        settings.paths.output_dir = str(output_dir.resolve())
    settings.paths.save_crops = save_crops
    settings.paths.debug = debug
    if debug_dir is not None:
        settings.paths.debug_dir = str(debug_dir)

    console.print("[bold cyan]Starting Chart Processor Pipeline...[/bold cyan]")
    console.print(
        f"Input: [green]{input_path}[/green] | Device: [yellow]{device}[/yellow] | "
        f"Detector: [magenta]{detector_model}[/magenta] | Verifier: [cyan]{verify_segments}[/cyan] | "
        f"Debug: [blue]{debug}[/blue]"
    )

    pipeline = ChartProcessingPipeline(settings=settings)

    if input_path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        result = pipeline.process_image_file(input_path)
        table = Table(title=f"Detection & Extraction Summary ({result['segment_id']})")
        table.add_column("Field", style="cyan")
        table.add_column("Value", style="white")
        table.add_row("Has Figure", str(result["has_figure"]))
        if result["has_figure"]:
            for fig in result["figures"]:
                table.add_row("Figure ID", fig["figure_id"])
                table.add_row("Type", str(fig["figure_type"]))
                table.add_row("Title", str(fig.get("title")))
                table.add_row("BBox", str([round(x, 3) for x in fig["bbox"]]))
                table.add_row("Searchable Text", fig["searchable_text"][:100] + "...")
        else:
            table.add_row("Status", "Early Exit / Filtered (0 output)")
        console.print(table)
    elif input_path.suffix.lower() in (".mp4", ".mkv", ".avi", ".mov", ".webm"):
        summary = pipeline.process_video_file(
            video_path=input_path,
            interval_sec=interval,
            scene_gate=scene_gate,
            run_extractor=run_extractor,
        )
        table = Table(title=f"Video Chart Processing Summary ({summary['video']})")
        table.add_column("Metric", style="cyan")
        table.add_column("Value", style="white")
        table.add_row("Device / Strategy", f"{summary['device']} / {summary['strategy']}")
        table.add_row(
            "Sampled / Unique / Cached",
            f"{summary['sampled_frames']} / {summary['unique_frames_evaluated']} / "
            f"{summary['cached_frames']} ({summary['cache_hit_pct']}%)",
        )
        table.add_row(
            "Model 1: Stage 1 YOLO",
            f"{summary['stage1_yolo_fps']:.2f} FPS ({summary['stage1_yolo_ms_per_frame']:.1f} ms/frame, {summary['stage1_yolo_time_sec']:.2f}s)",
        )
        table.add_row(
            "Model 2: Stage 2 TinyCLIP",
            f"{summary['stage2_tinyclip_fps']:.2f} FPS ({summary['stage2_tinyclip_ms_per_call']:.1f} ms/call across {summary['stage2_tinyclip_calls']} calls)",
        )
        table.add_row(
            "Combined Detector (Different Frames)",
            f"{summary['unique_detect_fps']:.2f} FPS ({summary['unique_detect_ms_per_frame']:.1f} ms/frame)",
        )
        table.add_row(
            "Model 3: SigLIP-2 Verifier",
            f"{summary['verifier_fps']:.2f} FPS ({summary['verifier_ms_per_segment']:.1f} ms/seg | checked={summary['verifier_calls']}, rejected={summary['rejected_segments']}, kept={summary['verified_segments_count']})",
        )
        if summary.get("extractor_calls", 0) > 0:
            table.add_row(
                f"Extractor ({summary['extractor_model']})",
                f"{summary['extractor_fps']:.2f} FPS ({summary['extractor_ms_per_segment']:.1f} ms/seg | extracted={summary['extractor_calls']} segs, {summary['extractor_time_sec']:.2f}s)",
            )
        table.add_row("Verified YES / NO Frames", f"{summary['yes_frames']} / {summary['no_frames']}")
        table.add_row(
            "End-to-End Stream",
            f"{summary['wall_time_sec']:.2f}s wall | {summary['cpu_time_sec']:.2f}s CPU | {summary['effective_stream_fps']:.2f} FPS",
        )
        console.print(table)
    else:
        console.print(f"[red]Unsupported file extension: {input_path.suffix}[/red]")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
