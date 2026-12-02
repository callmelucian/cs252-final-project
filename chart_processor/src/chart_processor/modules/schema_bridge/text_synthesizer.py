"""Synthesizes high-relevance text strings from ChartData for BM25 lexical search."""

from __future__ import annotations

from typing import List
from chart_processor.schemas.chart_data import ChartData


def synthesize_searchable_text(chart_data: ChartData) -> str:
    """Compile a dense, keyword-rich textual representation of the chart.

    Ensures that student queries matching slide titles, axis categories,
    visual colors, and geometric shapes score high in BM25 lexical search.
    """
    parts: List[str] = []

    # Title
    if chart_data.title:
        parts.append(chart_data.title.strip())

    # Figure Type
    type_str = chart_data.figure_type.value if hasattr(chart_data.figure_type, "value") else str(chart_data.figure_type)
    parts.append(f"Figure type: {type_str}.")

    # Axes & Categories
    if chart_data.axes:
        if chart_data.axes.x_axis:
            if chart_data.axes.x_axis.label:
                parts.append(f"X-axis: {chart_data.axes.x_axis.label}.")
            if chart_data.axes.x_axis.categories:
                cats = ", ".join(str(c) for c in chart_data.axes.x_axis.categories[:15])
                parts.append(f"Categories: {cats}.")

        if chart_data.axes.y_axis and chart_data.axes.y_axis.label:
            unit_str = f" ({chart_data.axes.y_axis.unit})" if chart_data.axes.y_axis.unit else ""
            parts.append(f"Y-axis: {chart_data.axes.y_axis.label}{unit_str}.")

    # Data Series Names
    if chart_data.data_series:
        series_names = [s.name for s in chart_data.data_series if s.name]
        if series_names:
            parts.append(f"Series: {', '.join(series_names)}.")

    # Visual Cues (Colors & Shapes)
    vc = chart_data.visual_cues
    if vc:
        if vc.color_palette:
            parts.append(f"Colors: {', '.join(vc.color_palette)}.")
        if vc.shapes:
            parts.append(f"Shapes: {', '.join(vc.shapes)}.")
        if vc.highlighted_element:
            parts.append(f"Highlight: {vc.highlighted_element}.")

    # Semantic Summary
    if chart_data.semantic_summary:
        parts.append(chart_data.semantic_summary.strip())

    return " ".join(parts)
