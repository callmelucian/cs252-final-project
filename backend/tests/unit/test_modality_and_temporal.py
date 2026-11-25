"""H7: OCR/ASR/visual attribution of hits and enforcement of parsed query constraints."""
import asyncio

import pytest

from app.pipeline.retrieval.intent_parser import DefaultIntentParser, parse_temporal
from app.pipeline.retrieval.ranker import ReciprocalRankFusionRanker
from app.schemas.pipeline import QuerySchema, ScoredCandidate, SearchModality
from app.services.mock_pipeline import run_mock_pipeline


def _rank(query, lexical, dense=(), ocr=None, asr=None, formulas=None):
    schema = QuerySchema(raw_prompt=query, topic=query)
    texts = {
        sid: " ".join([(ocr or {}).get(sid, ""), (formulas or {}).get(sid, ""), (asr or {}).get(sid, "")])
        for sid in {c.segment_id for c in [*lexical, *dense]}
    }
    return asyncio.run(
        ReciprocalRankFusionRanker().process(
            lexical_scores=list(lexical),
            dense_scores=list(dense),
            query_schema=schema,
            min_confidence=0.0,
            max_results=10,
            segment_texts_map=texts,
            segment_ocr_map=ocr or {},
            segment_asr_map=asr or {},
            segment_formula_map=formulas or {},
        )
    )


def test_speech_only_match_is_tagged_asr():
    out = _rank(
        "gradient descent",
        [ScoredCandidate(segment_id="s1", score=2.0)],
        ocr={"s1": "Optimization overview"},
        asr={"s1": "now we run gradient descent on the loss"},
    )
    assert out[0].matched_modalities == [SearchModality.ASR]


def test_slide_only_match_is_tagged_ocr():
    out = _rank(
        "gradient descent",
        [ScoredCandidate(segment_id="s1", score=2.0)],
        ocr={"s1": "Gradient Descent update rule"},
        asr={"s1": "let us look at this"},
    )
    assert out[0].matched_modalities == [SearchModality.OCR]


def test_formula_words_count_as_slide_text():
    out = _rank(
        "beta frac",
        [ScoredCandidate(segment_id="s1", score=2.0)],
        ocr={"s1": ""},
        asr={"s1": ""},
        formulas={"s1": "beta 1 frac"},
    )
    assert out[0].matched_modalities == [SearchModality.OCR]


def test_both_sources_and_dense_in_stable_order():
    out = _rank(
        "gradient descent",
        [ScoredCandidate(segment_id="s1", score=2.0)],
        dense=[ScoredCandidate(segment_id="s1", score=0.9)],
        ocr={"s1": "Gradient descent"},
        asr={"s1": "gradient descent again"},
    )
    assert out[0].matched_modalities == [SearchModality.OCR, SearchModality.ASR, SearchModality.VISUAL]


@pytest.mark.parametrize(
    "prompt, expected, topic",
    [
        ("backprop in the second half", "second half", "backprop"),
        ("towards the end of the lecture backprop", "second half", "backprop"),
        ("at the beginning of the video, the syllabus", "first half", "the syllabus"),
        ("first half of the lecture: matrices", "first half", "matrices"),
        ("when the restart started", None, "when the restart started"),
        ("CNN later layers", None, "CNN later layers"),
    ],
)
def test_parse_temporal(prompt, expected, topic):
    assert parse_temporal(prompt) == (expected, topic)


def test_parser_has_no_unused_visual_attrs():
    schema = asyncio.run(DefaultIntentParser().process("red bar chart in the second half"))
    assert schema.temporal == "second half"
    assert schema.topic == "red bar chart"
    assert "visual_attrs" not in schema.model_dump()


def test_search_temporal_filter_keeps_only_requested_half(client):
    upload = client.post(
        "/api/v1/videos/upload",
        files={"file": ("temporal.mp4", b"dummy", "video/mp4")},
        data={"title": "Temporal"},
    ).json()
    vid = upload["video_id"]
    asyncio.run(run_mock_pipeline(video_id=vid, job_id=upload["job_id"]))
    duration = client.get(f"/api/v1/videos/{vid}").json()["duration"]
    assert duration > 0

    for phrase, in_second in (("in the second half", True), ("in the first half", False)):
        res = client.post(
            "/api/v1/search",
            json={
                # Mock slides 2 (first half), 3 and 5 (second half) mention "layers".
                "query": f"layers {phrase}",
                "target": {"type": "video", "id": vid},
                "max_results": 10,
                "min_confidence": 0.0,
                "enable_vlm_verification": False,
            },
        ).json()
        assert res["parsed_schema"]["temporal"] == phrase.replace("in the ", "")
        assert res["hits"], phrase
        for hit in res["hits"]:
            midpoint = (hit["timestamp"] + hit["end_timestamp"]) / 2
            assert (midpoint >= duration / 2) == in_second, (phrase, hit["timestamp"])
