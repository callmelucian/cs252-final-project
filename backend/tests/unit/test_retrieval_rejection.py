"""
Unit tests for relevance thresholding and out-of-domain query rejection.
Validates fixes for [CRIT-02] Confidence Hallucination.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock
from app.pipeline.retrieval.ranker import ReciprocalRankFusionRanker
from app.pipeline.retrieval.verifier import PerceptualVisualVerifier
from app.pipeline.orchestrator import PipelineOrchestrator
from app.schemas.pipeline import (
    ScoredCandidate,
    QuerySchema,
    VLMVerificationRecord,
    SearchModality,
)
from app.schemas.search import SearchRequest, SearchTarget


@pytest.mark.anyio
async def test_ranker_rejection_low_absolute_score():
    """Candidates with trivially low raw scores (below MIN_ABSOLUTE_SCORE = 0.30) must be rejected."""
    ranker = ReciprocalRankFusionRanker()
    # Lexical is empty (out of domain), dense vector has very weak similarity (0.05)
    lexical = []
    dense = [
        ScoredCandidate(segment_id="seg_1", score=0.05),
        ScoredCandidate(segment_id="seg_2", score=0.02),
    ]
    schema = QuerySchema(raw_prompt="calculus derivatives", topic="calculus derivatives")

    candidates = await ranker.process(
        lexical_scores=lexical,
        dense_scores=dense,
        query_schema=schema,
        min_confidence=0.40,
        max_results=5,
    )

    # 0.05 * 2.0 = 0.10 < 0.30 -> should return empty list
    assert candidates == []


@pytest.mark.anyio
async def test_ranker_confidence_scaling_weak_matches():
    """Weak candidate matches should have scaled confidence and not falsely report 0.99."""
    ranker = ReciprocalRankFusionRanker()
    # Moderate dense similarity (0.25 * 2 = 0.50 raw score)
    lexical = []
    dense = [
        ScoredCandidate(segment_id="seg_1", score=0.25),
        ScoredCandidate(segment_id="seg_2", score=0.10),
    ]
    schema = QuerySchema(raw_prompt="weak conceptual query")

    candidates = await ranker.process(
        lexical_scores=lexical,
        dense_scores=dense,
        query_schema=schema,
        min_confidence=0.40,
        max_results=5,
    )

    # Top hit has raw score 0.50 -> conf_scale = 0.50 -> conf = 0.50 (not 0.99!)
    # seg_2 has raw score 0.20 -> ratio = 0.40 -> conf = 0.20 < 0.40 -> filtered out
    assert len(candidates) == 1
    assert candidates[0].segment_id == "seg_1"
    assert candidates[0].confidence == 0.50


@pytest.mark.anyio
async def test_perceptual_verifier_rejection_zero_overlap():
    """Perceptual verifier must reject candidates when lexical and visual overlap are 0.0."""
    verifier = PerceptualVisualVerifier()
    res = await verifier.process(
        keyframe_image="mock_keyframe.png",
        raw_prompt="calculus derivatives",
        ocr_context="Analytic and Synthetic Morphology across World Languages",
        asr_context="Today we talk about linguistic typology and Greenberg universals.",
    )

    assert res.is_verified is False
    assert res.adjusted_confidence == 0.20
    assert "No lexical overlap" in res.reason


@pytest.mark.anyio
async def test_orchestrator_skips_unverified_candidates():
    """Orchestrator must discard candidates where VLM verifier returns is_verified=False."""
    mock_verifier = AsyncMock()
    mock_verifier.process.return_value = VLMVerificationRecord(
        is_verified=False,
        adjusted_confidence=0.20,
        reason="Rejected: out-of-domain query.",
    )

    mock_ranker = AsyncMock()
    from app.schemas.pipeline import CandidateRecord
    mock_ranker.process.return_value = [
        CandidateRecord(
            segment_id="seg_test",
            confidence=0.90,
            matched_modalities=[SearchModality.VISUAL],
        )
    ]

    mock_db = MagicMock()
    mock_seg = MagicMock()
    mock_seg.id = "seg_test"
    mock_seg.video_id = "vid_test"
    mock_seg.start_time = 0.0
    mock_seg.end_time = 30.0
    mock_seg.ocr_text = "Some text"
    mock_seg.asr_transcript = "Some audio"
    mock_seg.keyframe_path = "path/to/frame.jpg"
    mock_seg.video = MagicMock(title="Test Video")

    # Mock DB query
    query_mock = MagicMock()
    filter_mock = MagicMock()
    filter_mock.first.return_value = mock_seg
    query_mock.filter.return_value = filter_mock
    mock_db.query.return_value = query_mock

    orch = PipelineOrchestrator(
        ranker=mock_ranker,
        verifier=mock_verifier,
    )

    req = SearchRequest(
        query="calculus derivatives",
        target=SearchTarget(type="video", id="vid_test"),
        min_confidence=0.40,
        enable_vlm_verification=True,
    )

    search_res = await orch.execute_search(db=mock_db, req=req)

    # Since verifier returned is_verified=False, the candidate must be skipped!
    assert search_res.results_count == 0
    assert search_res.hits == []


@pytest.mark.anyio
async def test_orchestrator_verifies_all_candidates_in_one_batch():
    """Orchestrator sends all candidates to the verifier in one process_batch call and keeps only verified ones."""
    from app.pipeline.retrieval.verifier import BaseVLMVerifier
    from app.schemas.pipeline import CandidateRecord

    class RecordingVerifier(BaseVLMVerifier):
        def __init__(self):
            self.batch_calls = []

        async def process(self, keyframe_image, raw_prompt, ocr_context="", asr_context=""):
            raise AssertionError("orchestrator should use process_batch")

        async def process_batch(self, items, raw_prompt):
            self.batch_calls.append([it.ocr_context for it in items])
            return [
                VLMVerificationRecord(is_verified=(n != 1), adjusted_confidence=0.9, reason=f"verdict {n}")
                for n in range(len(items))
            ]

    mock_ranker = AsyncMock()
    mock_ranker.process.return_value = [
        CandidateRecord(segment_id=f"seg_{n}", confidence=0.9, matched_modalities=[SearchModality.OCR])
        for n in range(3)
    ]

    segs = []
    for n in range(3):
        s = MagicMock()
        s.id, s.video_id, s.start_time, s.end_time = f"seg_{n}", "vid_test", n * 10.0, n * 10.0 + 10
        s.ocr_text, s.asr_transcript, s.keyframe_path = f"ocr {n}", f"asr {n}", f"kf_{n}.jpg"
        s.video = MagicMock(title="Test Video")
        segs.append(s)
    from app.models.db_models import SegmentModel

    seg_query = MagicMock()
    seg_query.filter.return_value.first.side_effect = segs
    other_query = MagicMock()
    mock_db = MagicMock()
    mock_db.query.side_effect = lambda model, *a: seg_query if model is SegmentModel else other_query

    verifier = RecordingVerifier()
    orch = PipelineOrchestrator(ranker=mock_ranker, verifier=verifier)
    req = SearchRequest(
        query="regression line",
        target=SearchTarget(type="video", id="vid_test"),
        min_confidence=0.40,
        enable_vlm_verification=True,
    )
    res = await orch.execute_search(db=mock_db, req=req)

    assert verifier.batch_calls == [["ocr 0", "ocr 1", "ocr 2"]]
    assert [h.segment_id for h in res.hits] == ["seg_0", "seg_2"]
    assert [h.hit_rank for h in res.hits] == [1, 2]
    assert res.hits[1].reason == "verdict 2"
