"""Local Hugging Face re-ranker (Module 10 alternative). The cross-encoder is always faked."""
import asyncio

import pytest

from app.pipeline.notes.study_note import StudyNoteMoment, study_note_generator_for
from app.pipeline.retrieval import hf_reranker, providers
from app.pipeline.retrieval.hf_reranker import (
    MAX_PASSAGE_CHARS,
    HuggingFaceRerankVerifier,
    build_passage,
)
from app.pipeline.retrieval.verifier import DefaultVLMVerifier, FastVLMVerifier, VerificationItem

pytestmark = pytest.mark.unit

QUERY = "where is gradient descent explained"
ON_TOPIC = VerificationItem(b"img", "Gradient descent: w <- w - lr * grad L", "we update the weights step by step")
OFF_TOPIC = VerificationItem(b"img", "Course logistics and grading", "the exam is on Friday")
PICTURE_ONLY = VerificationItem(b"img", "", "")


class FakeCrossEncoder:
    """Returns a high logit when the passage mentions 'gradient', a low one otherwise."""

    def __init__(self, calls):
        self.calls = calls

    def predict(self, pairs, show_progress_bar=False):
        self.calls.append(list(pairs))
        return [4.0 if "gradient" in passage.lower() else -4.0 for _, passage in pairs]


def _verifier(monkeypatch, threshold=0.35, model=None):
    calls: list = []
    verifier = HuggingFaceRerankVerifier(threshold=threshold)
    monkeypatch.setattr(verifier, "_model", lambda: model if model is not None else FakeCrossEncoder(calls))
    return verifier, calls


def test_scores_relevant_and_irrelevant_candidates(monkeypatch):
    verifier, calls = _verifier(monkeypatch)
    records, warning = asyncio.run(verifier.verify_with_warning([ON_TOPIC, OFF_TOPIC], QUERY))
    assert warning is None
    keep, drop = records
    assert keep.is_verified and keep.adjusted_confidence == pytest.approx(0.98)  # sigmoid(4)=0.982, clipped
    assert not drop.is_verified and drop.adjusted_confidence == pytest.approx(0.05)  # sigmoid(-4)=0.018, clipped
    assert "cross-encoder/ms-marco-MiniLM-L6-v2" in keep.reason and "relevance 0.98" in keep.reason
    assert len(keep.reason) <= 500


def test_one_model_call_per_batch_and_order_kept(monkeypatch):
    verifier, calls = _verifier(monkeypatch)
    records = asyncio.run(verifier.process_batch([OFF_TOPIC, ON_TOPIC, OFF_TOPIC], QUERY))
    assert len(calls) == 1 and len(calls[0]) == 3
    assert [r.is_verified for r in records] == [False, True, False]
    assert all(q == QUERY for q, _ in calls[0])


def test_threshold_decides(monkeypatch):
    # sigmoid(4) = 0.982: kept at 0.9, rejected at 0.99
    loose, _ = _verifier(monkeypatch, threshold=0.9)
    strict, _ = _verifier(monkeypatch, threshold=0.99)
    assert asyncio.run(loose.process(b"img", QUERY, ON_TOPIC.ocr_context)).is_verified
    assert not asyncio.run(strict.process(b"img", QUERY, ON_TOPIC.ocr_context)).is_verified


def test_picture_only_slide_goes_to_local_check(monkeypatch):
    verifier, calls = _verifier(monkeypatch)
    records = asyncio.run(verifier.process_batch([PICTURE_ONLY, ON_TOPIC], QUERY))
    assert len(calls[0]) == 1  # only the slide with text reached the model
    assert not records[0].reason.startswith("Hugging Face")
    assert records[1].reason.startswith("Hugging Face")


def test_model_failure_falls_back_with_warning(monkeypatch):
    class Broken:
        def predict(self, pairs, show_progress_bar=False):
            raise OSError("could not download the model")

    verifier, _ = _verifier(monkeypatch, model=Broken())
    records, warning = asyncio.run(verifier.verify_with_warning([ON_TOPIC, OFF_TOPIC], QUERY))
    assert "basic text check" in warning
    assert len(records) == 2 and all(not r.reason.startswith("Hugging Face") for r in records)


def test_load_failure_is_caught(monkeypatch):
    verifier = HuggingFaceRerankVerifier()

    def no_model():
        raise ImportError("sentence-transformers is missing")

    monkeypatch.setattr(verifier, "_model", no_model)
    records, warning = asyncio.run(verifier.verify_with_warning([ON_TOPIC], QUERY))
    assert warning and len(records) == 1


def test_empty_batch():
    assert asyncio.run(HuggingFaceRerankVerifier().verify_with_warning([], QUERY)) == ([], None)


def test_passage_keeps_slide_text_first_and_is_cut():
    assert build_passage("  Title   line ", "speech") == "Title line speech"
    assert build_passage("", "only speech") == "only speech"
    long = build_passage("OCR " * 10, "word " * 1000)
    assert len(long) == MAX_PASSAGE_CHARS and long.startswith("OCR OCR")


def test_settings_from_environment(monkeypatch):
    monkeypatch.setenv("HF_RERANK_MODEL", "cross-encoder/other")
    monkeypatch.setenv("HF_RERANK_THRESHOLD", "0.6")
    monkeypatch.setenv("HF_RERANK_DEVICE", "cuda")
    v = HuggingFaceRerankVerifier()
    assert (v.model_name, v.threshold, v.device) == ("cross-encoder/other", 0.6, "cuda")
    monkeypatch.setenv("HF_RERANK_THRESHOLD", "not-a-number")
    assert HuggingFaceRerankVerifier().threshold == hf_reranker.DEFAULT_HF_RERANK_THRESHOLD


def test_provider_choice_and_options(monkeypatch):
    real, mock = FastVLMVerifier(), DefaultVLMVerifier()
    assert isinstance(providers.select_verifier(real, "hf_local"), HuggingFaceRerankVerifier)
    assert providers.select_verifier(mock, "hf_local") is mock  # a mock server stays offline

    option = {o["id"]: o for o in providers.provider_options(real)}["hf_local"]
    assert option["label"] == "Local (Hugging Face)" and option["model"] == hf_reranker.hf_rerank_model()

    monkeypatch.setattr(providers, "hf_rerank_available", lambda: False)
    option = {o["id"]: o for o in providers.provider_options(real)}["hf_local"]
    assert not option["available"] and "sentence-transformers" in option["unavailable_reason"]


def test_study_note_with_hf_choice_is_an_outline():
    moments = [StudyNoteMoment(video_title="L1", start_time=0, end_time=5, ocr_text="trees")]
    result = asyncio.run(study_note_generator_for("hf_local").process("NB", moments))
    assert not result.ai_generated and "Local (Hugging Face)" in result.warning
