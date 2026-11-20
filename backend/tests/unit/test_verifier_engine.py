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
    )
    assert res.is_verified is True
    assert res.adjusted_confidence == 0.92
    assert "VGG-19" in res.reason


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


@pytest.mark.anyio
async def test_fast_vlm_verifier_mocked_gemini_api(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-mock-api-key")

    mock_model = MagicMock()
    mock_resp = MagicMock()
    mock_resp.text = "Verified: Keyframe clearly displays ResNet skip connection block."
    mock_model.generate_content_async = AsyncMock(return_value=mock_resp)

    mock_genai = MagicMock()
    mock_genai.GenerativeModel.return_value = mock_model

    mock_google = MagicMock()
    mock_google.generativeai = mock_genai

    with patch.dict("sys.modules", {"google": mock_google, "google.generativeai": mock_genai}):
        verifier = FastVLMVerifier(model_name="gemini-1.5-flash")
        res = await verifier.process(
            keyframe_image="test.png",
            raw_prompt="find ResNet diagram",
            ocr_context="ResNet skip connection",
            asr_context="residual learning",
        )
        assert res.is_verified is True
        assert res.adjusted_confidence == 0.95
        assert "Verified: Keyframe clearly displays ResNet" in res.reason


def test_orchestrator_verifier_env_flag(monkeypatch):
    monkeypatch.delenv("USE_REAL_VERIFIER", raising=False)
    stage_default = get_default_verifier_stage()
    assert isinstance(stage_default, DefaultVLMVerifier)

    monkeypatch.setenv("USE_REAL_VERIFIER", "1")
    stage_real = get_default_verifier_stage()
    assert isinstance(stage_real, FastVLMVerifier)
