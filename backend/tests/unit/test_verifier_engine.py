"""
Tests for Module 10: Vision-Language Model (VLM) Visual Verifier (Default, Perceptual, and FastVLMVerifier).
"""
import os
from unittest.mock import MagicMock, patch, AsyncMock
import pytest

from app.pipeline.retrieval.verifier import (
    DefaultVLMVerifier,
    PerceptualVisualVerifier,
    FastVLMVerifier,
)
from app.pipeline.orchestrator import get_default_verifier_stage


@pytest.mark.anyio
async def test_default_verifier_regression():
    verifier = DefaultVLMVerifier()
    res = await verifier.process(
        keyframe_image="mock_keyframe.png",
        raw_prompt="Show me the VGG-19 architectural comparison table",
        ocr_context="VGG-19 vs VGG-16 comparison table: depth, parameters, top-5 error",
    )
    assert res.is_verified is True
    assert res.adjusted_confidence == 0.92
    assert "VGG-19" in res.reason


@pytest.mark.anyio
async def test_default_verifier_rejects_zero_overlap():
    """A2: the mock verifier must not approve out-of-domain candidates."""
    verifier = DefaultVLMVerifier()
    res = await verifier.process(
        keyframe_image="mock_keyframe.png",
        raw_prompt="what is the derivative of a function",
        ocr_context="Syntax: phrase structure rules and constituency",
        asr_context="a sentence is a noun phrase followed by a verb phrase",
    )
    assert res.is_verified is False
    assert res.adjusted_confidence < 0.5


@pytest.mark.anyio
async def test_perceptual_verifier_with_context(tmp_path):
    kf_path = tmp_path / "slide_001.png"
    kf_path.write_bytes(b"\x89PNG\r\n\x1a\n")

    verifier = PerceptualVisualVerifier()
    res = await verifier.process(
        keyframe_image=str(kf_path),
        raw_prompt="find table of loss functions",
        ocr_context="Comparison Table of Loss Functions: Cross-Entropy, MSE, Huber",
        asr_context="Now we look at the table showing loss functions and their gradients.",
    )
    assert res.is_verified is True
    assert res.adjusted_confidence >= 0.70
    assert "Perceptually verified" in res.reason


@pytest.mark.anyio
async def test_fast_vlm_verifier_offline_fallback(monkeypatch, tmp_path):
    # Ensure no API key is present
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    verifier = FastVLMVerifier()
    res = await verifier.process(
        keyframe_image="test.png",
        raw_prompt="find ResNet architecture diagram",
        ocr_context="Deep Residual Learning for Image Recognition architecture",
        asr_context="Here is the diagram showing residual skip connections",
    )
    assert res.is_verified is True
    assert "Perceptually verified" in res.reason


class _FakeGeminiClient:
    """Mimics google-genai's client.aio.models.generate_content; never touches the network."""

    def __init__(self, answer=None, exc=None):
        self.calls = []
        response = MagicMock()
        response.text = answer

        async def generate_content(model, contents):
            self.calls.append({"model": model, "contents": contents})
            if exc is not None:
                raise exc
            return response

        self.aio = MagicMock()
        self.aio.models.generate_content = generate_content


def _fast_verifier(client, **kw):
    return FastVLMVerifier(client_factory=lambda api_key: client, **kw)


@pytest.mark.anyio
async def test_fast_vlm_verifier_gemini_yes(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-mock-api-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-flash")
    client = _FakeGeminiClient(answer="YES. Keyframe clearly displays a ResNet skip connection block.")
    verifier = _fast_verifier(client)
    res = await verifier.process(
        keyframe_image="missing.png",
        raw_prompt="find ResNet diagram",
        ocr_context="ResNet skip connection",
        asr_context="residual learning",
    )
    assert res.is_verified is True
    assert res.adjusted_confidence == FastVLMVerifier.VERIFIED_CONFIDENCE
    assert "ResNet skip connection" in res.reason
    assert client.calls[0]["model"] == "gemini-test-flash"
    assert "YES or NO" in client.calls[0]["contents"][-1]


@pytest.mark.anyio
@pytest.mark.parametrize("answer", ["NO - the slide is about syntax.", "**No**, unrelated.", "no"])
async def test_fast_vlm_verifier_gemini_no_rejects(monkeypatch, answer):
    monkeypatch.setenv("GEMINI_API_KEY", "test-mock-api-key")
    verifier = _fast_verifier(_FakeGeminiClient(answer=answer))
    res = await verifier.process(
        keyframe_image="missing.png",
        raw_prompt="find ResNet diagram",
        ocr_context="ResNet skip connection diagram",
    )
    assert res.is_verified is False
    assert res.adjusted_confidence == FastVLMVerifier.REJECTED_CONFIDENCE


@pytest.mark.anyio
@pytest.mark.parametrize(
    "client",
    [_FakeGeminiClient(exc=RuntimeError("quota exceeded")), _FakeGeminiClient(answer="Maybe, hard to say.")],
    ids=["api_error", "unparseable"],
)
async def test_fast_vlm_verifier_falls_back_to_perceptual(monkeypatch, client):
    monkeypatch.setenv("GEMINI_API_KEY", "test-mock-api-key")
    verifier = _fast_verifier(client)
    # Out-of-domain candidate: perceptual fallback must reject it.
    res = await verifier.process(
        keyframe_image="missing.png",
        raw_prompt="calculus derivatives",
        ocr_context="Phonology: vowels and consonants",
    )
    assert res.is_verified is False
    assert "out-of-domain" in res.reason


def test_fast_vlm_verifier_default_model(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert FastVLMVerifier().model_name == "gemini-3.8-flash"


def test_orchestrator_verifier_env_flag(monkeypatch):
    monkeypatch.delenv("USE_REAL_VERIFIER", raising=False)
    stage_default = get_default_verifier_stage()
    assert isinstance(stage_default, DefaultVLMVerifier)

    monkeypatch.setenv("USE_REAL_VERIFIER", "1")
    stage_real = get_default_verifier_stage()
    assert isinstance(stage_real, FastVLMVerifier)
