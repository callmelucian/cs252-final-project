"""Command Line Interface for Chart Processor."""

from __future__ import annotations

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
        help="Path to lecture slide image file or video segment.",
        exists=True,
    ),
    output_dir: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Directory to write output JSON and visual reports (defaults to chart_processor/output).",
    ),
    gpu_cap: float = typer.Option(
        0.70,
        "--gpu-cap",
        help="Hard VRAM allocation fraction ceiling (0.10 to 0.90).",
    ),
    extractor_model: str = typer.Option(
        "qwen2-vl",
        "--extractor-model",
        help="VLM backend: 'qwen2-vl', 'smol-vlm', or 'deplot'.",
    ),
    detector_model: str = typer.Option(
        "yolo",
        "--detector-model",
        help="Layout detector strategy: 'yolo', 'doclaynet', 'pp-doclayout', or 'two-stage'.",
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
        True,
        "--save-crops/--no-save-crops",
        help="Save cropped figure images and annotated keyframes to disk.",
    ),
    log_level: str = typer.Option(
        "INFO",
        "--log-level",
        help="Logging level: DEBUG, INFO, WARNING, ERROR.",
    ),
):
    """Process a lecture slide or video segment and extract structured chart data."""
    logging.basicConfig(level=getattr(logging, log_level.upper(), logging.INFO))

    settings = PipelineSettings.load_from_yaml()
    settings.hardware.gpu_cap = gpu_cap
    settings.models.extractor_model = extractor_model
    settings.models.detector_model = detector_model
    settings.sampling.curator_method = curator_method
    settings.resolution.detection_max_size = detection_max_size
    settings.resolution.extraction_max_pixels = extraction_max_pixels
    if output_dir is not None:
        settings.paths.output_dir = str(output_dir)
    settings.paths.save_crops = save_crops

    console.print(f"[bold cyan]Starting Chart Processor Pipeline...[/bold cyan]")
    console.print(f"Input: [green]{input_path}[/green] | Extractor: [yellow]{extractor_model}[/yellow] | VRAM Cap: [magenta]{gpu_cap * 100:.0f}%[/magenta]")

    pipeline = ChartProcessingPipeline(settings=settings)

    if input_path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        result = pipeline.process_image_file(input_path)
    else:
        console.print(f"[red]Currently only image file processing is supported directly via CLI without segmentation index.[/red]")
        raise typer.Exit(code=1)

    table = Table(title="Extraction Results")
    table.add_column("Property", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Segment ID", str(result.get("segment_id")))
    table.add_row("Has Figure", str(result.get("has_figure")))
    table.add_row("Figures Found", str(len(result.get("figures", []))))

    for fig in result.get("figures", []):
        table.add_row(f"Figure [{fig.get('figure_id')}]", f"{fig.get('title')} ({fig.get('figure_type')})")
        table.add_row("Searchable Text", fig.get("searchable_text", "")[:80] + "...")

    console.print(table)
    console.print(f"[bold green]Complete![/bold green] Results saved to: [underline]{pipeline.output_dir}[/underline]")


def main():
    app()


if __name__ == "__main__":
    main()
