"""
Tests for Module 9: ReciprocalRankFusionRanker figure type boost hyperparameter.
"""
import pytest
from app.pipeline.retrieval.ranker import ReciprocalRankFusionRanker
from app.schemas.pipeline import ScoredCandidate, QuerySchema, FigureType, SearchModality


@pytest.mark.anyio
async def test_ranker_without_figure_boost():
    ranker = ReciprocalRankFusionRanker()
    lexical = [
        ScoredCandidate(segment_id="seg_1", score=10.0),
        ScoredCandidate(segment_id="seg_2", score=5.0),
    ]
    dense = [
        ScoredCandidate(segment_id="seg_1", score=0.8),
        ScoredCandidate(segment_id="seg_2", score=0.9),
    ]
    schema = QuerySchema(raw_prompt="explain gradient descent", topic="gradient descent")

    candidates = await ranker.process(
        lexical_scores=lexical,
        dense_scores=dense,
        query_schema=schema,
        min_confidence=0.40,
        max_results=5,
    )

    assert len(candidates) == 2
    assert candidates[0].segment_id == "seg_1"
    assert candidates[0].confidence > candidates[1].confidence


@pytest.mark.anyio
async def test_ranker_with_figure_boost():
    ranker = ReciprocalRankFusionRanker()
    # seg_1 has higher raw lexical score, seg_2 has lower raw lexical score but matches the requested table figure
    lexical = [
        ScoredCandidate(segment_id="seg_1", score=10.0),
        ScoredCandidate(segment_id="seg_2", score=9.0),
    ]
    dense = [
        ScoredCandidate(segment_id="seg_1", score=0.5),
        ScoredCandidate(segment_id="seg_2", score=0.5),
    ]
    # Query explicitly requests a TABLE
    schema = QuerySchema(
        raw_prompt="show me the comparison table",
        topic="comparison table",
        figure_type=FigureType.TABLE,
    )
    # seg_2 has a table, seg_1 has no figures
    segment_figures_map = {
        "seg_1": ["diagram"],
        "seg_2": ["table"],
    }

    # Before boost:
    # seg_1 raw = 10.0 + 0.5*2 = 11.0
    # seg_2 raw = 9.0 + 0.5*2 = 10.0
    # With figure_type_boost = 1.20:
    # seg_2 boosted = 10.0 * 1.20 = 12.0 -> seg_2 should now rank #1!
    candidates = await ranker.process(
        lexical_scores=lexical,
        dense_scores=dense,
        query_schema=schema,
        min_confidence=0.40,
        max_results=5,
        figure_type_boost=1.20,
        segment_figures_map=segment_figures_map,
    )

    assert len(candidates) == 2
    assert candidates[0].segment_id == "seg_2"
    assert SearchModality.VISUAL in candidates[0].matched_modalities
