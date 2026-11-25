"""Unit tests for schema bridge and searchable text synthesis (Module 4)."""

from chart_processor.modules.schema_bridge.validator import build_segment_figure_record
from chart_processor.modules.schema_bridge.text_synthesizer import synthesize_searchable_text
from chart_processor.schemas.detection import BoundingBox, DetectionBox, FigureType
from chart_processor.schemas.chart_data import (
    AxesConfig,
    AxisData,
    ChartData,
    DataSeries,
    VisualCues,
)


def test_synthesize_searchable_text():
    """Verify searchable text contains all critical keywords."""
    chart = ChartData(
        figure_type=FigureType.BAR_CHART,
        title="ILSVRC 2014 CNN Comparison",
        axes=AxesConfig(
            x_axis=AxisData(label="Model", categories=["VGG-16", "VGG-19", "GoogLeNet"]),
            y_axis=AxisData(label="Top-5 Error", unit="%"),
        ),
        data_series=[DataSeries(name="Top-5 Error", values=[7.4, 7.3, 6.7])],
        visual_cues=VisualCues(
            color_palette=["red", "blue"],
            highlighted_element="19 layers label",
            shapes=["vertical bars"],
        ),
        semantic_summary="Comparison showing VGG-19 with 19 layers.",
    )

    text = synthesize_searchable_text(chart)
    assert "ILSVRC 2014 CNN Comparison" in text
    assert "VGG-19" in text
    assert "Top-5 Error" in text
    assert "red, blue" in text
    assert "19 layers label" in text


def test_build_segment_figure_record():
    """Verify conversion from DetectionBox + ChartData to SegmentFigureRecord."""
    det_box = DetectionBox(
        bbox=BoundingBox(x1=0.1, y1=0.2, x2=0.8, y2=0.9),
        figure_type=FigureType.BAR_CHART,
        confidence=0.92,
        label="chart",
    )
    chart = ChartData(
        figure_type=FigureType.BAR_CHART,
        title="Sample Title",
        semantic_summary="Sample summary",
    )

    rec = build_segment_figure_record("fig_01", det_box, chart)
    assert rec.figure_id == "fig_01"
    assert rec.bbox == [0.1, 0.2, 0.8, 0.9]
    assert rec.title == "Sample Title"
    assert len(rec.searchable_text) > 0
