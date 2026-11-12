"""
Abstract base class and default implementation for Module 6: Prompt Intent Parser.
"""
from abc import ABC, abstractmethod
import re
from typing import Optional

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import QuerySchema, VisualAttrs, FigureType


class BaseIntentParser(BasePipelineStage, ABC):
    """Contract: raw_prompt -> QuerySchema."""

    @property
    def name(self) -> str:
        return "intent_parser"

    @abstractmethod
    async def process(self, raw_prompt: str) -> QuerySchema:
        pass


class DefaultIntentParser(BaseIntentParser):
    """
    Default rule-based intent parser.
    Extracts topic, figure type cues, visual attributes, and quotes.
    Teammates can swap this with an LLM-based / DSPy prompt parser.
    """

    async def process(self, raw_prompt: str) -> QuerySchema:
        lower = raw_prompt.lower()

        # Detect figure type
        fig_type: Optional[FigureType] = None
        if any(w in lower for w in ["bar graph", "chart", "plot", "histogram", "graph"]):
            fig_type = FigureType.CHART
        elif any(w in lower for w in ["diagram", "flowchart", "architecture", "pipeline"]):
            fig_type = FigureType.DIAGRAM
        elif any(w in lower for w in ["table", "matrix", "rows", "columns"]):
            fig_type = FigureType.TABLE
        elif any(w in lower for w in ["formula", "equation", "math", "latex"]):
            fig_type = FigureType.EQUATION
        elif any(w in lower for w in ["code", "snippet", "implementation", "pseudocode"]):
            fig_type = FigureType.CODE
        elif any(w in lower for w in ["image", "photo", "picture"]):
            fig_type = FigureType.IMAGE

        # Extract quoted on-screen text
        quotes = re.findall(r'["\'](.*?)["\']', raw_prompt)
        on_screen = quotes[0] if quotes else None

        # Visual attrs
        shapes = []
        if "bar graph" in lower or "bar chart" in lower:
            shapes.append("bar graph")
        elif "pie chart" in lower:
            shapes.append("pie chart")

        colors = []
        for c in ["red", "blue", "green", "yellow", "black", "white", "purple"]:
            if c in lower:
                colors.append(c)

        # Temporal cues
        temporal = None
        if "second half" in lower or "later" in lower:
            temporal = "second half"
        elif "beginning" in lower or "start" in lower or "first half" in lower:
            temporal = "first half"

        return QuerySchema(
            raw_prompt=raw_prompt,
            topic=raw_prompt,
            on_screen_text=on_screen,
            figure_type=fig_type,
            visual_attrs=VisualAttrs(shapes=shapes, colors=colors),
            temporal=temporal,
        )
