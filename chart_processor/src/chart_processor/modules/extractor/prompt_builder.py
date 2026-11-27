"""Prompt builder for Vision-Language Models to enforce structured JSON output."""

from __future__ import annotations

import json
from typing import Dict, Any


DEFAULT_EXTRACTION_SYSTEM_PROMPT = """You are an expert AI system for academic lecture video understanding.
You are given a cropped image of a chart, graph, or diagram from a lecture slide.
Analyze the visual and textual elements carefully.
Output a valid JSON object strictly matching this schema:
{
  "figure_type": "<bar_chart|line_plot|pie_chart|scatter_plot|flowchart|neural_network|diagram|table>",
  "title": "<Extracted title or null>",
  "axes": {
    "x_axis": {"label": "<X-axis title or null>", "categories": ["<item1>", "<item2>"]},
    "y_axis": {"label": "<Y-axis title or null>", "unit": "<unit or null>", "range": [<min>, <max>]}
  },
  "data_series": [
    {"name": "<Series name>", "values": [<number or string values>]}
  ],
  "visual_cues": {
    "color_palette": ["<color1>", "<color2>"],
    "highlighted_element": "<Specific highlighted bar, node, shape, or annotation, or null>",
    "shapes": ["<e.g. vertical bars, bell curve, rectangular boxes>"]
  },
  "semantic_summary": "<1-2 sentence high-level summary of the main concept or trend>"
}

Important Rules:
1. Output ONLY the JSON object. Do not include markdown preamble, conversational filler, or notes.
2. If certain fields (like axes or title) do not exist (e.g. for a flowchart or neural network diagram), set them to null.
3. For visual_cues, accurately list the prominent colors and geometric shapes visible.
"""


def build_vlm_prompt(system_prompt: str = DEFAULT_EXTRACTION_SYSTEM_PROMPT) -> str:
    """Format prompt string for VLM instruction."""
    return system_prompt.strip()
