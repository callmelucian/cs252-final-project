"""
Search verification rounds: each round sends up to SEARCH_VERIFY_BATCH_SIZE ranked
candidates (default 10, never fewer than max_results) to the verifier; when it rejects
all of them, the next batch is verified, for at most SEARCH_MAX_VERIFY_ROUNDS rounds
(default 2). At most max_results hits are returned.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.db_models import SegmentModel
from app.pipeline.orchestrator import PipelineOrchestrator
from app.pipeline.retrieval.verifier import BaseVLMVerifier
from app.schemas.pipeline import CandidateRecord, SearchModality, VLMVerificationRecord
from app.schemas.search import SearchRequest, SearchTarget


@pytest.fixture(autouse=True)
def _default_round_settings(monkeypatch):
    monkeypatch.delenv("SEARCH_MAX_VERIFY_ROUNDS", raising=False)
    monkeypatch.delenv("SEARCH_VERIFY_BATCH_SIZE", raising=False)


class SelectiveVerifier(BaseVLMVerifier):
    """Accepts only the candidates whose OCR text is in `accept`; records every batch."""

    def __init__(self, accept=()):
        self.accept = set(accept)
        self.batch_calls = []

    async def process(self, keyframe_image, raw_prompt, ocr_context="", asr_context=""):
        raise AssertionError("orchestrator should use process_batch")

    async def process_batch(self, items, raw_prompt):
        self.batch_calls.append([it.ocr_context for it in items])
        return [
            VLMVerificationRecord(
                is_verified=it.ocr_context in self.accept, adjusted_confidence=0.9, reason=f"verdict {it.ocr_context}"
            )
            for it in items
        ]


def _names(a, b):
    return [f"s{n}" for n in range(a, b)]


def _setup(n_candidates, verifier):
    ranker = AsyncMock()
    ranker.process.return_value = [
        CandidateRecord(segment_id=f"seg_{n}", confidence=0.9, matched_modalities=[SearchModality.OCR])
        for n in range(n_candidates)
    ]
    segs = []
    for n in range(n_candidates):
        s = MagicMock()
        s.id, s.video_id, s.start_time, s.end_time = f"seg_{n}", "vid_test", n * 10.0, n * 10.0 + 10
        s.ocr_text, s.asr_transcript, s.keyframe_path = f"s{n}", f"asr {n}", f"kf_{n}.jpg"
        s.video = MagicMock(title="Test Video")
        segs.append(s)
    seg_query = MagicMock()
    # Segments are looked up one by one, in ranked order, as each round is verified.
    seg_query.filter.return_value.first.side_effect = segs
    other_query = MagicMock()
    db = MagicMock()
    db.query.side_effect = lambda model, *a: seg_query if model is SegmentModel else other_query
    orch = PipelineOrchestrator(ranker=ranker, verifier=verifier)
    return orch, ranker, db


def _req(enable_vlm=True, max_results=5):
    return SearchRequest(
        query="regression line",
        target=SearchTarget(type="video", id="vid_test"),
        max_results=max_results,
        min_confidence=0.40,
        enable_vlm_verification=enable_vlm,
    )


@pytest.mark.anyio
async def test_first_round_sends_ten_candidates_in_one_request():
    verifier = SelectiveVerifier(accept={"s2", "s8"})
    orch, ranker, db = _setup(20, verifier)

    res = await orch.execute_search(db=db, req=_req())

    assert verifier.batch_calls == [_names(0, 10)]
    assert [h.segment_id for h in res.hits] == ["seg_2", "seg_8"]
    # The ranked pool covers both rounds: 10 per round x 2 rounds.
    assert ranker.process.call_args.kwargs["max_results"] == 20


@pytest.mark.anyio
async def test_hits_capped_at_max_results_in_ranked_order():
    verifier = SelectiveVerifier(accept=set(_names(0, 10)))
    orch, _, db = _setup(10, verifier)

    res = await orch.execute_search(db=db, req=_req(max_results=5))

    assert [h.segment_id for h in res.hits] == [f"seg_{n}" for n in range(5)]
    assert [h.hit_rank for h in res.hits] == [1, 2, 3, 4, 5]


@pytest.mark.anyio
async def test_empty_first_round_moves_to_next_candidates():
    verifier = SelectiveVerifier(accept={"s13", "s15"})
    orch, _, db = _setup(20, verifier)

    res = await orch.execute_search(db=db, req=_req())

    assert verifier.batch_calls == [_names(0, 10), _names(10, 20)]
    assert [h.segment_id for h in res.hits] == ["seg_13", "seg_15"]
    assert [h.hit_rank for h in res.hits] == [1, 2]


@pytest.mark.anyio
async def test_stops_after_two_rounds():
    verifier = SelectiveVerifier(accept={"s22"})  # only reachable in a third round
    orch, _, db = _setup(30, verifier)

    res = await orch.execute_search(db=db, req=_req())

    assert len(verifier.batch_calls) == 2
    assert res.hits == []


@pytest.mark.anyio
async def test_stops_when_candidates_run_out():
    verifier = SelectiveVerifier()
    orch, _, db = _setup(13, verifier)

    res = await orch.execute_search(db=db, req=_req())

    assert verifier.batch_calls == [_names(0, 10), _names(10, 13)]
    assert res.hits == []


@pytest.mark.anyio
async def test_batch_never_smaller_than_max_results(monkeypatch):
    monkeypatch.setenv("SEARCH_VERIFY_BATCH_SIZE", "3")
    verifier = SelectiveVerifier()
    orch, ranker, db = _setup(20, verifier)

    await orch.execute_search(db=db, req=_req(max_results=5))

    assert verifier.batch_calls[0] == _names(0, 5)
    assert ranker.process.call_args.kwargs["max_results"] == 10


@pytest.mark.anyio
async def test_rounds_and_batch_configurable_via_env(monkeypatch):
    monkeypatch.setenv("SEARCH_MAX_VERIFY_ROUNDS", "1")
    monkeypatch.setenv("SEARCH_VERIFY_BATCH_SIZE", "6")
    verifier = SelectiveVerifier(accept={"s8"})
    orch, ranker, db = _setup(20, verifier)

    res = await orch.execute_search(db=db, req=_req())

    assert verifier.batch_calls == [_names(0, 6)]
    assert res.hits == []
    assert ranker.process.call_args.kwargs["max_results"] == 6


@pytest.mark.anyio
async def test_no_verification_keeps_single_pool():
    verifier = SelectiveVerifier()
    orch, ranker, db = _setup(5, verifier)

    res = await orch.execute_search(db=db, req=_req(enable_vlm=False))

    assert verifier.batch_calls == []
    assert len(res.hits) == 5
    assert ranker.process.call_args.kwargs["max_results"] == 5
