"""End-to-end integration test for ChartProcessingPipeline on real lecture slide."""

from pathlib import Path
import pytest
from chart_processor.pipeline import ChartProcessingPipeline
from chart_processor.config.settings import PipelineSettings


def test_pipeline_on_real_lecture_sample(real_lecture_slide_path, tmp_path):
    """Verify full pipeline execution on the official lecture fixture (image_b973d7c2.jpg)."""
    settings = PipelineSettings.load_from_yaml()
    settings.paths.output_dir = str(tmp_path / "output")
    settings.paths.save_crops = True
    settings.models.extractor_model = "qwen2-vl"

    pipeline = ChartProcessingPipeline(settings=settings)

    result = pipeline.process_image_file(real_lecture_slide_path)

    # 1. Structure verification
    assert result["has_figure"] is True
    assert result["segment_id"] == "image_b973d7c2"
    assert len(result["figures"]) >= 1

    first_fig = result["figures"][0]
    assert first_fig["figure_id"] == "image_b973d7c2_fig_01"
    assert len(first_fig["bbox"]) == 4
    assert len(first_fig["searchable_text"]) > 10

    # 2. Output file generation verification
    out_dir = tmp_path / "output"
    assert (out_dir / "chart_data.json").exists()
    assert (out_dir / "visual_report.md").exists()
    assert (out_dir / "annotated_keyframes" / "image_b973d7c2_detected.png").exists()
    assert (out_dir / "cropped_figures" / "image_b973d7c2_fig_01.png").exists()
