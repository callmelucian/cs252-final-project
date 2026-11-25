"""
Abstract base class and default implementation for Module 6: Prompt Intent Parser.
"""
from abc import ABC, abstractmethod
import re
from typing import Optional, Tuple

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import QuerySchema, FigureType


# Explicit position-in-lecture phrases -> QuerySchema.temporal. Only whole phrases count
# ("start" alone would also match "started", "restart", ...). The orchestrator keeps only
# segments whose midpoint lies in that half of the video.
_LECTURE = r"(?:lecture|video|talk|class|session)"
_TEMPORAL_PATTERNS = (
    ("second half", re.compile(
        rf"\b(?:in\s+)?(?:the\s+)?(?:second|latter|last)\s+half(?:\s+of\s+the\s+{_LECTURE})?\b"
        rf"|\b(?:later|late)\s+in\s+the\s+{_LECTURE}\b"
        rf"|\b(?:towards?|near|at)\s+the\s+end(?:\s+of\s+the\s+{_LECTURE})?\b",
        re.I,
    )),
    ("first half", re.compile(
        rf"\b(?:in\s+)?(?:the\s+)?first\s+half(?:\s+of\s+the\s+{_LECTURE})?\b"
        rf"|\b(?:early|earlier)\s+in\s+the\s+{_LECTURE}\b"
        rf"|\b(?:at|near|towards?)\s+the\s+(?:beginning|start)(?:\s+of\s+the\s+{_LECTURE})?\b"
        rf"|\b(?:beginning|start)\s+of\s+the\s+{_LECTURE}\b",
        re.I,
    )),
)


def parse_temporal(prompt: str) -> Tuple[Optional[str], str]:
    """Return (temporal constraint or None, prompt with the matched phrase removed)."""
    for label, pattern in _TEMPORAL_PATTERNS:
        if pattern.search(prompt):
            stripped = re.sub(r"\s{2,}", " ", pattern.sub(" ", prompt)).strip(" ,.;:")
            return label, stripped or prompt
    return None, prompt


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
    Extracts the topic, figure type cues, quoted on-screen text and an explicit
    first-half / second-half position constraint (all of which retrieval applies).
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

        # Position in the lecture; the phrase is removed from the topic so it does not
        # count as content words in retrieval.
        temporal, topic = parse_temporal(raw_prompt)

        return QuerySchema(
            raw_prompt=raw_prompt,
            topic=topic,
            on_screen_text=on_screen,
            figure_type=fig_type,
            temporal=temporal,
        )
