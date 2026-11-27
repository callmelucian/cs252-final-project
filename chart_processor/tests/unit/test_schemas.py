"""Unit tests for Pydantic schema validation and serialization contracts."""

import pytest
from pydantic import ValidationError
from chart_processor.schemas.detection import BoundingBox, DetectionBox, FigureType, SlideLayoutResult
from chart_processor.schemas.chart_data import (
    AxesConfig,
    AxisData,
    ChartData,
    DataSeries,
    SegmentFigureRecord,
    VisualCues,
)


def test_bounding_box_valid():
    """Verify BoundingBox instantiation and normalized coordinate validation."""
    bbox = BoundingBox(x1=0.1, y1=0.2, x2=0.8, y2=0.9)
    assert bbox.as_tuple() == (0.1, 0.2, 0.8, 0.9)
    assert bbox.area == pytest.approx(0.7 * 0.7)


def test_bounding_box_inverted_coordinates_raise_error():
    """Verify that x2 < x1 or y2 < y1 triggers validation error."""
    with pytest.raises(ValidationError):
        BoundingBox(x1=0.8, y1=0.2, x2=0.2, y2=0.9)

    with pytest.raises(ValidationError):
        BoundingBox(x1=0.1, y1=0.9, x2=0.8, y2=0.2)


def test_bounding_box_out_of_bounds_raise_error():
    """Verify that coordinates outside [0.0, 1.0] raise error."""
    with pytest.raises(ValidationError):
        BoundingBox(x1=-0.1, y1=0.0, x2=1.0, y2=1.0)

    with pytest.raises(ValidationError):
        BoundingBox(x1=0.0, y1=0.0, x2=1.1, y2=1.0)


def test_chart_data_serialization():
    """Verify full ChartData instantiation and JSON dumping."""
    chart = ChartData(
        figure_type=FigureType.LINE_PLOT,
        title="The Normal Distribution (68-95-99.7 Rule)",
        axes=AxesConfig(
            x_axis=AxisData(label="Standard Deviations from Mean", unit="sigma"),
            y_axis=AxisData(label="Probability Density"),
        ),
        data_series=[
            DataSeries(name="Empirical Coverage", values=[68.0, 95.0, 99.7])
        ],
        visual_cues=VisualCues(
            color_palette=["blue"],
            highlighted_element="Mean dashed vertical line",
            shapes=["bell curve", "Gaussian"],
        ),
        semantic_summary="Gaussian distribution illustrating the empirical 68-95-99.7 rule.",
    )

    data_json = chart.model_dump()
    assert data_json["figure_type"] == "line_plot"
    assert data_json["title"] == "The Normal Distribution (68-95-99.7 Rule)"
    assert data_json["axes"]["x_axis"]["unit"] == "sigma"
    assert len(data_json["visual_cues"]["shapes"]) == 2


def test_segment_figure_record_contract():
    """Verify canonical SegmentFigureRecord required for project proposal integration."""
    record = SegmentFigureRecord(
        figure_id="seg_001_fig_01",
        figure_type=FigureType.LINE_PLOT,
        bbox=[0.68, 0.14, 0.94, 0.38],
        title="The Normal Distribution",
        visual_cues=VisualCues(color_palette=["blue"]),
        semantic_summary="Normal distribution bell curve",
        searchable_text="The Normal Distribution. line_plot showing Probability Density. Blue bell curve.",
    )

    dumped = record.model_dump()
    assert dumped["figure_id"] == "seg_001_fig_01"
    assert "searchable_text" in dumped
    assert dumped["bbox"] == [0.68, 0.14, 0.94, 0.38]
