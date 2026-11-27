"""
B2: quoted on-screen text in the prompt (QuerySchema.on_screen_text) boosts segments
whose OCR text contains that phrase, and counts as relevance evidence for the gate.
"""
import pytest

from app.pipeline.retrieval.intent_parser import DefaultIntentParser
from app.pipeline.retrieval.ranker import ReciprocalRankFusionRanker
from app.schemas.pipeline import ScoredCandidate

OCR = {
    "seg_a": "Loss functions overview: cross-entropy, hinge",
    "seg_b": "Theorem 3.2: Universal Approximation",
}
ASR = {"seg_a": "we compare several losses", "seg_b": "any continuous function can be approximated"}
TEXTS = {k: f"{OCR[k]} {ASR[k]}" for k in OCR}


async def _rank(prompt, lexical, dense=()):
    schema = await DefaultIntentParser().process(prompt)
    return await ReciprocalRankFusionRanker(dense_min_cosine=0.60).process(
        lexical_scores=list(lexical),
        dense_scores=list(dense),
        query_schema=schema,
        min_confidence=0.0,
        segment_texts_map=TEXTS,
        segment_ocr_map=OCR,
    )


@pytest.mark.anyio
async def test_quoted_on_screen_text_boosts_matching_segment():
    # Without the boost seg_a (score 2.0) outranks seg_b (1.8).
    lexical = [ScoredCandidate(segment_id="seg_a", score=2.0), ScoredCandidate(segment_id="seg_b", score=1.8)]
    out = await _rank('slide with "universal approximation" and function loss', lexical)
    assert out[0].segment_id == "seg_b"


@pytest.mark.anyio
async def test_quoted_text_match_passes_gate_on_its_own():
    # One content term of many matches, but the exact quoted phrase is on screen.
    out = await _rank('where is "Theorem 3.2" proved by the professor using induction', [
        ScoredCandidate(segment_id="seg_b", score=0.9)
    ])
    assert [c.segment_id for c in out] == ["seg_b"]


@pytest.mark.anyio
async def test_quote_not_on_screen_gives_no_boost():
    out = await _rank('"gradient clipping" theorem', [ScoredCandidate(segment_id="seg_b", score=1.0)])
    assert out == []
