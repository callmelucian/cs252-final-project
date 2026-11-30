"""
Abstract base class and default implementation for Module 6: Prompt Intent Parser.
"""
from abc import ABC, abstractmethod
import re
from typing import List, Optional

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import QuerySchema, VisualAttrs, FigureType


# Cue words per figure type, matched as whole words (an optional plural "s" is allowed),
# so "photosynthesis" is not an image query and "encoder" is not a code query.
_FIGURE_TYPE_WORDS = [
    (FigureType.CHART, ["bar graph", "chart", "plot", "histogram", "graph"]),
    (FigureType.DIAGRAM, ["diagram", "flowchart", "architecture", "pipeline"]),
    (FigureType.TABLE, ["table", "matrix", "matrices", "row", "column"]),
    (FigureType.EQUATION, ["formula", "equation", "math", "maths", "latex"]),
    (FigureType.CODE, ["code", "snippet", "implementation", "pseudocode"]),
    (FigureType.IMAGE, ["image", "photo", "picture"]),
]
_COLORS = ["red", "blue", "green", "yellow", "black", "white", "purple"]
_QUOTE_RE = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d')


def _has_any(text: str, words: List[str]) -> bool:
    """True when any of the words or phrases occurs in text as a whole word (plural 's' allowed)."""
    return any(re.search(rf"\b{re.escape(w)}s?\b", text) for w in words)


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

        # Detect figure type (first matching group wins)
        fig_type: Optional[FigureType] = None
        for candidate, words in _FIGURE_TYPE_WORDS:
            if _has_any(lower, words):
                fig_type = candidate
                break

        # Quoted on-screen text: straight or curly double quotes only, so apostrophes
        # ("what's the professor's ...") are not mistaken for quotes.
        on_screen = None
        quote = _QUOTE_RE.search(raw_prompt)
        if quote:
            on_screen = (quote.group(1) or quote.group(2) or "").strip() or None

        # Visual attrs
        shapes = []
        if _has_any(lower, ["bar graph", "bar chart"]):
            shapes.append("bar graph")
        elif _has_any(lower, ["pie chart"]):
            shapes.append("pie chart")

        colors = [c for c in _COLORS if _has_any(lower, [c])]

        # Temporal cues
        temporal = None
        if _has_any(lower, ["second half", "later"]):
            temporal = "second half"
        elif _has_any(lower, ["beginning", "start", "first half"]):
            temporal = "first half"

        return QuerySchema(
            raw_prompt=raw_prompt,
            topic=raw_prompt,
            on_screen_text=on_screen,
            figure_type=fig_type,
            visual_attrs=VisualAttrs(shapes=shapes, colors=colors),
            temporal=temporal,
        )
