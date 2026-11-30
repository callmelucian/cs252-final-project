"""
Abstract base class and default implementation for Module 6: Prompt Intent Parser.
"""
from abc import ABC, abstractmethod
import re
from typing import List, Optional, Tuple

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
    Extracts the topic, figure type cues, quoted on-screen text and an explicit
    first-half / second-half position constraint (all of which retrieval applies).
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
