"""Search over videos that are still being indexed (progressive indexing)."""
import asyncio
from pathlib import Path
from types import SimpleNamespace

from app.pipeline.retrieval.ranker import ReciprocalRankFusionRanker
from app.pipeline.retrieval.verifier import BaseVLMVerifier, DefaultVLMVerifier, FastVLMVerifier
from app.schemas.pipeline import QuerySchema, ScoredCandidate, VLMVerificationRecord
from app.services.index_state import is_partial, is_searchable, search_warnings


def _rank(dense, texts, partial=None, lexical=()):
    ranker = ReciprocalRankFusionRanker(dense_min_cosine=0.6, partial_confidence_scale=0.6)
    return asyncio.run(ranker.process(
        lexical_scores=[ScoredCandidate(segment_id=s, score=v) for s, v in lexical],
        dense_scores=[ScoredCandidate(segment_id=s, score=v) for s, v in dense.items()],
        query_schema=QuerySchema(raw_prompt="residual skip connections"),
        min_confidence=0.4, max_results=5,
        segment_texts_map=texts, segment_ocr_map={}, partial_segment_ids=partial,
    ))


def test_text_less_visual_matches_are_dropped_without_partial_flag():
    """Today's behaviour: low cosine + no text match -> rejected (unchanged)."""
    assert _rank({"a": 0.12, "b": 0.05}, {"a": "", "b": ""}) == []


def test_partial_segments_skip_the_gates_and_rank_by_score():
    out = _rank({"a": 0.12, "b": 0.05}, {"a": "", "b": ""}, partial={"a", "b"})
    assert [c.segment_id for c in out] == ["a"]  # b: 0.05/0.12 * 0.6 = 0.25 < 0.4
    assert out[0].confidence == 0.6


def test_full_matches_keep_their_ranking_next_to_partial_ones():
    out = _rank({"full": 0.7, "part": 0.1}, {"full": "residual skip connections", "part": ""}, partial={"part"},
                lexical=[("full", 3.0)])
    assert out[0].segment_id == "full"


def test_partial_segments_survive_when_full_ones_fail_the_absolute_gate():
    out = _rank({"full": 0.01, "part": 0.1}, {"full": "residual skip connections", "part": ""}, partial={"part"})
    assert [c.segment_id for c in out] == ["part"]


def _video(**kw):
    base = dict(id="v", title="Lecture", status="processing", index_version=1,
                indexed_modalities='["visual"]', ocr_slides_indexed=0, slide_count=5)
    base.update(kw)
    return SimpleNamespace(**base)


def test_index_state_rules():
    assert is_partial(_video()) and is_searchable(_video())
    assert not is_searchable(_video(index_version=0, indexed_modalities="[]"))
    assert is_searchable(_video(status="ready", index_version=0, indexed_modalities="[]"))  # legacy video
    assert not is_partial(_video(status="ready"))


def test_search_warnings():
    w = search_warnings([
        _video(title="A", indexed_modalities='["visual", "asr", "ocr"]', ocr_slides_indexed=2),
        _video(title="B", index_version=0, indexed_modalities="[]"),
        _video(title="C", status="ready", indexed_modalities='["visual", "asr"]'),
        _video(title="D", status="ready", indexed_modalities='["visual", "asr", "ocr"]'),
    ])
    assert w == [
        "'A' is still being indexed (searchable so far: slide images, speech, slide text; slide text for 2/5 slides); "
        "results may be incomplete.",
        "'B' is still being indexed and cannot be searched yet.",
        "'C' was indexed without slide text (a processing stage failed); results may be incomplete.",
    ]


def test_only_image_verifiers_judge_text_less_slides(monkeypatch):
    assert DefaultVLMVerifier().sees_images is False
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert FastVLMVerifier().sees_images is False  # no key: text-only local fallback
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    assert FastVLMVerifier().sees_images is True


def test_image_verifier_receives_text_less_partial_candidates():
    from app.pipeline.orchestrator import PipelineOrchestrator
    from app.schemas.pipeline import CandidateRecord
    from app.schemas.search import SearchRequest, SearchTarget

    class _ImageVerifier(BaseVLMVerifier):
        sees_images = True
        seen = []

        async def process(self, keyframe_image, raw_prompt, ocr_context="", asr_context=""):
            self.seen.append(keyframe_image)
            return VLMVerificationRecord(is_verified=True, adjusted_confidence=0.9, reason="Looks right.")

    seg = SimpleNamespace(id="s1", video_id="v", keyframe_path="kf.jpg", ocr_text="", asr_transcript="",
                          start_time=0.0, end_time=5.0, video=SimpleNamespace(title="Lecture"))
    db = SimpleNamespace(query=lambda *a: SimpleNamespace(filter=lambda *a: SimpleNamespace(first=lambda: seg)))
    orch = PipelineOrchestrator(verifier=_ImageVerifier())
    req = SearchRequest(query="residual", target=SearchTarget(type="video", id="v"))
    hits = asyncio.run(orch._verify_candidates(
        db, req, [CandidateRecord(segment_id="s1", confidence=0.6, matched_modalities=[])], {"v"}, {"v": ["visual"]}
    ))
    # Stored keyframe paths are relative to KEYFRAMES_DIR; the verifier gets the absolute file.
    from app.core.database import KEYFRAMES_DIR
    # Compare resolved paths: on Windows the temp dir may be spelled in 8.3 short form
    # (C:\Users\MRMINH~1) in KEYFRAMES_DIR but long form (C:\Users\MR MINH) once resolved.
    assert [Path(p).resolve() for p in _ImageVerifier.seen] == [(KEYFRAMES_DIR / "kf.jpg").resolve()]
    assert hits[0].reason == "Looks right." and hits[0].partial_index and hits[0].indexed_modalities == ["visual"]
