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
    assert "comparison" in res.reason and "table" in res.reason  # the words it matched, nothing invented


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


def _fake_gemini_client(parsed=None, text=None, exc=None):
    """Fake google-genai client: client.aio.models.generate_content(...) -> response."""
    resp = MagicMock()
    resp.parsed = parsed
    resp.text = text
    gen = AsyncMock(side_effect=exc) if exc else AsyncMock(return_value=resp)
    client = MagicMock()
    client.aio.models.generate_content = gen
    return client


def _gemini_verifier_with(monkeypatch, client, ladder=None):
    pytest.importorskip("google.genai")
    monkeypatch.setenv("GEMINI_API_KEY", "test-mock-api-key")
    monkeypatch.setattr(FastVLMVerifier, "_cooldowns", {})
    if ladder:
        monkeypatch.setenv("GEMINI_MODELS", ",".join(ladder))
        verifier = FastVLMVerifier()
    else:
        verifier = FastVLMVerifier(model_name="gemini-test")
    monkeypatch.setattr(verifier, "_get_client", lambda api_key: client)
    return verifier


@pytest.fixture
def keyframe(tmp_path):
    kf = tmp_path / "slide.jpg"
    kf.write_bytes(b"\xff\xd8\xff\xe0fake-jpeg")
    return str(kf)


def _image_parts(contents):
    return [c for c in contents if getattr(c, "inline_data", None) is not None]


@pytest.mark.anyio
async def test_gemini_verifier_accepts_match_and_sends_image(monkeypatch, keyframe):
    from app.pipeline.retrieval.verifier import _GeminiBatchVerdict, _GeminiVerdict

    client = _fake_gemini_client(
        parsed=_GeminiBatchVerdict(
            verdicts=[_GeminiVerdict(candidate=1, match=True, confidence=0.88, reason="Shows the ResNet block.")]
        )
    )
    verifier = _gemini_verifier_with(monkeypatch, client)
    res = await verifier.process(keyframe_image=keyframe, raw_prompt="find ResNet diagram", ocr_context="ResNet")

    assert res.is_verified is True
    assert res.adjusted_confidence == 0.88
    assert res.reason == "Gemini: Shows the ResNet block."
    parts = _image_parts(client.aio.models.generate_content.call_args.kwargs["contents"])
    assert len(parts) == 1  # keyframe image is attached
    assert parts[0].inline_data.mime_type == "image/jpeg"


@pytest.mark.anyio
async def test_gemini_batch_uses_one_request_and_keeps_order(monkeypatch, tmp_path):
    from app.pipeline.retrieval.verifier import VerificationItem

    kfs = []
    for n in range(3):
        p = tmp_path / f"seg_{n}.jpg"
        p.write_bytes(b"\xff\xd8\xff\xe0" + bytes([n]))
        kfs.append(str(p))
    # Verdicts come back out of order; candidate 2 is rejected.
    client = _fake_gemini_client(
        text='{"verdicts": ['
        '{"candidate": 3, "match": true, "confidence": 0.7, "reason": "third"},'
        '{"candidate": 1, "match": true, "confidence": 0.9, "reason": "first"},'
        '{"candidate": 2, "match": false, "confidence": 0.95, "reason": "second is off-topic"}]}'
    )
    verifier = _gemini_verifier_with(monkeypatch, client)
    items = [VerificationItem(kf, f"ocr {n}", f"asr {n}") for n, kf in enumerate(kfs)]
    recs = await verifier.process_batch(items, "query")

    assert client.aio.models.generate_content.call_count == 1
    assert len(_image_parts(client.aio.models.generate_content.call_args.kwargs["contents"])) == 3
    assert [r.reason for r in recs] == ["Gemini: first", "Gemini: second is off-topic", "Gemini: third"]
    assert [r.is_verified for r in recs] == [True, False, True]


@pytest.mark.anyio
async def test_gemini_batch_missing_verdict_and_unreadable_image_fall_back(monkeypatch, keyframe):
    from app.pipeline.retrieval.verifier import VerificationItem

    # Only candidate 1 of the 2 sent gets a verdict; the missing keyframe is never sent.
    client = _fake_gemini_client(
        text='{"verdicts": [{"candidate": 1, "match": true, "confidence": 0.8, "reason": "ok"}]}'
    )
    verifier = _gemini_verifier_with(monkeypatch, client)
    items = [
        VerificationItem(keyframe, "loss table", ""),
        VerificationItem("missing.jpg", "loss table", ""),
        VerificationItem(keyframe, "loss table", ""),
    ]
    recs = await verifier.process_batch(items, "loss table")

    assert len(_image_parts(client.aio.models.generate_content.call_args.kwargs["contents"])) == 2
    assert recs[0].reason == "Gemini: ok"
    assert "Perceptually verified" in recs[1].reason  # unreadable image -> fallback
    assert "Perceptually verified" in recs[2].reason  # no verdict returned -> fallback


@pytest.mark.anyio
async def test_gemini_verifier_rejects_off_topic(monkeypatch, keyframe):
    # Regression: the old code returned is_verified=True whatever Gemini answered.
    client = _fake_gemini_client(
        parsed=None,
        text='{"verdicts": [{"candidate": 1, "match": false, "confidence": 0.97, '
        '"reason": "Slide is about statistics, not cooking."}]}',
    )
    verifier = _gemini_verifier_with(monkeypatch, client)
    res = await verifier.process(keyframe_image=keyframe, raw_prompt="how do I cook pasta")

    assert res.is_verified is False
    assert "statistics" in res.reason


@pytest.mark.anyio
async def test_gemini_verifier_falls_back_on_api_error(monkeypatch, keyframe):
    client = _fake_gemini_client(exc=RuntimeError("503 UNAVAILABLE"))
    verifier = _gemini_verifier_with(monkeypatch, client)
    res = await verifier.process(
        keyframe_image=keyframe, raw_prompt="loss functions table", ocr_context="Table of loss functions"
    )
    assert "Perceptually verified" in res.reason


@pytest.mark.anyio
async def test_gemini_verifier_pauses_after_quota_error(monkeypatch, keyframe):
    err = RuntimeError(
        "429 RESOURCE_EXHAUSTED. {'quotaId': 'GenerateRequestsPerMinutePerProjectPerModel-FreeTier', 'retryDelay': '30s'}"
    )
    client = _fake_gemini_client(exc=err)
    verifier = _gemini_verifier_with(monkeypatch, client)

    await verifier.process(keyframe_image=keyframe, raw_prompt="loss table", ocr_context="loss table")
    await verifier.process(keyframe_image=keyframe, raw_prompt="loss table", ocr_context="loss table")

    assert client.aio.models.generate_content.call_count == 1  # second call skipped during cooldown
    assert FastVLMVerifier._cooldown_left("gemini-test") > 25


_QUOTA_429 = "429 RESOURCE_EXHAUSTED. {'quotaId': 'GenerateRequestsPerDayPerProjectPerModel-FreeTier', 'retryDelay': '600s'}"
_OK_BATCH = '{"verdicts": [{"candidate": 1, "match": true, "confidence": 0.9, "reason": "ok"}]}'


def _per_model_client(behaviour):
    """Fake client whose response depends on the model: behaviour[model] is an Exception or a JSON text."""
    async def generate_content(model, contents, config):
        b = behaviour[model]
        if isinstance(b, Exception):
            raise b
        resp = MagicMock()
        resp.parsed = None
        resp.text = b
        return resp

    client = MagicMock()
    client.aio.models.generate_content = AsyncMock(side_effect=generate_content)
    return client


def _models_called(client):
    return [c.kwargs["model"] for c in client.aio.models.generate_content.call_args_list]


@pytest.mark.anyio
async def test_ladder_climbs_to_next_model_when_out_of_quota(monkeypatch, keyframe):
    client = _per_model_client({"m1": RuntimeError(_QUOTA_429), "m2": _OK_BATCH, "m3": _OK_BATCH})
    verifier = _gemini_verifier_with(monkeypatch, client, ladder=["m1", "m2", "m3"])

    res = await verifier.process(keyframe_image=keyframe, raw_prompt="q")
    assert res.reason == "Gemini: ok"
    assert _models_called(client) == ["m1", "m2"]

    # m1 is now paused, so the next search goes straight to m2.
    await verifier.process(keyframe_image=keyframe, raw_prompt="q")
    assert _models_called(client) == ["m1", "m2", "m2"]
    assert FastVLMVerifier._cooldown_left("m1") > 500


@pytest.mark.anyio
async def test_ladder_skips_busy_and_retired_models(monkeypatch, keyframe):
    client = _per_model_client({
        "m1": RuntimeError("503 UNAVAILABLE. high demand"),
        "m2": RuntimeError("404 NOT_FOUND. model no longer available"),
        "m3": _OK_BATCH,
    })
    verifier = _gemini_verifier_with(monkeypatch, client, ladder=["m1", "m2", "m3"])
    res = await verifier.process(keyframe_image=keyframe, raw_prompt="q")

    assert res.reason == "Gemini: ok"
    assert _models_called(client) == ["m1", "m2", "m3"]
    assert 0 < FastVLMVerifier._cooldown_left("m1") <= FastVLMVerifier.BUSY_COOLDOWN_S  # 503: short pause
    assert FastVLMVerifier._cooldown_left("m2") > FastVLMVerifier.BUSY_COOLDOWN_S  # 404: long pause

    # m1 (busy) and m2 (retired) are both skipped on the next search.
    await verifier.process(keyframe_image=keyframe, raw_prompt="q")
    assert _models_called(client) == ["m1", "m2", "m3", "m3"]


@pytest.mark.parametrize("msg", [
    "503 UNAVAILABLE. {'message': 'The model is overloaded. Please try again later.'}",
    "504 DEADLINE_EXCEEDED. upstream timeout",
])
def test_busy_model_is_paused_for_busy_cooldown(monkeypatch, msg):
    monkeypatch.setattr(FastVLMVerifier, "_cooldowns", {})
    monkeypatch.delenv("GEMINI_BUSY_COOLDOWN_S", raising=False)
    why = FastVLMVerifier._classify_error("m-busy", RuntimeError(msg))
    assert "paused 60s" in why
    left = FastVLMVerifier._cooldown_left("m-busy")
    assert FastVLMVerifier.BUSY_COOLDOWN_S == 60.0
    assert 55 < left <= 60


def test_busy_cooldown_is_overridable_by_env(monkeypatch):
    monkeypatch.setattr(FastVLMVerifier, "_cooldowns", {})
    monkeypatch.setenv("GEMINI_BUSY_COOLDOWN_S", "5")
    FastVLMVerifier._classify_error("m-busy", RuntimeError("503 UNAVAILABLE"))
    assert 0 < FastVLMVerifier._cooldown_left("m-busy") <= 5


def test_other_errors_do_not_pause(monkeypatch):
    monkeypatch.setattr(FastVLMVerifier, "_cooldowns", {})
    FastVLMVerifier._classify_error("m-x", ValueError("bad JSON in response"))
    FastVLMVerifier._classify_error("m-y", RuntimeError("500 INTERNAL. Request id 5034"))
    assert FastVLMVerifier._cooldown_left("m-x") <= 0
    assert FastVLMVerifier._cooldown_left("m-y") <= 0


@pytest.mark.anyio
async def test_ladder_uses_local_fallback_only_when_every_model_fails(monkeypatch, keyframe):
    client = _per_model_client({"m1": RuntimeError(_QUOTA_429), "m2": RuntimeError(_QUOTA_429)})
    verifier = _gemini_verifier_with(monkeypatch, client, ladder=["m1", "m2"])

    res = await verifier.process(keyframe_image=keyframe, raw_prompt="loss table", ocr_context="loss table")
    assert "Perceptually verified" in res.reason
    assert _models_called(client) == ["m1", "m2"]

    # Both paused: no further API calls at all.
    await verifier.process(keyframe_image=keyframe, raw_prompt="loss table", ocr_context="loss table")
    assert _models_called(client) == ["m1", "m2"]


def test_ladder_from_env(monkeypatch):
    from app.pipeline.retrieval.verifier import DEFAULT_GEMINI_LADDER

    monkeypatch.setenv("GEMINI_MODELS", " a , b,a ,, c ")
    assert FastVLMVerifier().models == ["a", "b", "c"]

    monkeypatch.delenv("GEMINI_MODELS")
    monkeypatch.setenv("GEMINI_MODEL", "custom")
    assert FastVLMVerifier().models == ["custom", *DEFAULT_GEMINI_LADDER]

    monkeypatch.delenv("GEMINI_MODEL")
    assert FastVLMVerifier().models == list(DEFAULT_GEMINI_LADDER)
    assert FastVLMVerifier(model_name="only").models == ["only"]


@pytest.mark.anyio
async def test_gemini_verifier_falls_back_when_keyframe_missing(monkeypatch):
    client = _fake_gemini_client(exc=AssertionError("should not be called"))
    verifier = _gemini_verifier_with(monkeypatch, client)
    res = await verifier.process(keyframe_image="does_not_exist.jpg", raw_prompt="xyz", ocr_context="abc")

    client.aio.models.generate_content.assert_not_called()
    assert res.is_verified is False  # perceptual fallback: no overlap -> rejected


def test_orchestrator_verifier_env_flag(monkeypatch):
    monkeypatch.delenv("USE_REAL_VERIFIER", raising=False)
    stage_default = get_default_verifier_stage()
    assert isinstance(stage_default, DefaultVLMVerifier)

    monkeypatch.setenv("USE_REAL_VERIFIER", "1")
    stage_real = get_default_verifier_stage()
    assert isinstance(stage_real, FastVLMVerifier)


@pytest.mark.anyio
async def test_mock_verifier_reason_does_not_invent_image_content():
    """The mock verifier compares words only; its reason must not describe the image.

    It used to answer "Keyframe visually depicts ResNet residual skip connections." for any
    query mentioning resnet, whatever the slide showed, and the UI displayed that.
    """
    res = await DefaultVLMVerifier().process(
        keyframe_image="",
        raw_prompt="resnet residual connections",
        ocr_context="Gradient descent with residual error terms",
    )
    assert res.is_verified
    assert "depicts" not in res.reason.lower() and "skip connections" not in res.reason.lower()
    assert "residual" in res.reason


@pytest.mark.anyio
async def test_perceptual_verifier_keyframe_bonus_needs_an_existing_file(tmp_path):
    """The +0.10 keyframe bonus used to apply to any non-empty path, even a missing file."""
    keyframe = tmp_path / "kf.jpg"
    keyframe.write_bytes(b"\xff\xd8 fake jpeg")
    args = dict(raw_prompt="gradient descent", ocr_context="gradient descent step size")
    verifier = PerceptualVisualVerifier()
    with_file = await verifier.process(keyframe_image=str(keyframe), **args)
    missing = await verifier.process(keyframe_image=str(tmp_path / "missing.jpg"), **args)
    assert round(with_file.adjusted_confidence - missing.adjusted_confidence, 4) == 0.10
