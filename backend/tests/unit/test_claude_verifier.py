"""Claude verifier and per-search provider choice. The SDK client is always faked."""
import asyncio
from types import SimpleNamespace

import pytest

from app.pipeline.notes.study_note import ClaudeStudyNoteGenerator, StudyNoteMoment, study_note_generator_for
from app.pipeline.retrieval import providers
from app.pipeline.retrieval.claude_verifier import ClaudeVerifier
from app.pipeline.retrieval.verifier import (
    DefaultVLMVerifier,
    FastVLMVerifier,
    PerceptualVisualVerifier,
    VerificationItem,
    _GeminiBatchVerdict,
)

pytestmark = pytest.mark.unit

ITEM = VerificationItem(b"\xff\xd8fake-jpeg", "binary search tree", "")


def _fake_client(calls, stop_reason="end_turn", error=None):
    async def parse(**kwargs):
        calls.append(kwargs)
        if error:
            raise error
        parsed = _GeminiBatchVerdict(verdicts=[{"candidate": 1, "match": True, "confidence": 0.9, "reason": "tree"}])
        return SimpleNamespace(stop_reason=stop_reason, parsed_output=parsed)

    return SimpleNamespace(messages=SimpleNamespace(parse=parse))


def _verifier(monkeypatch, **fake):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    calls: list = []
    verifier = ClaudeVerifier()
    monkeypatch.setattr(verifier, "_get_client", lambda key: _fake_client(calls, **fake))
    return verifier, calls


def test_claude_verdict_is_used(monkeypatch):
    verifier, calls = _verifier(monkeypatch)
    records, warning = asyncio.run(verifier.verify_with_warning([ITEM], "binary search tree"))
    assert warning is None
    assert records[0].is_verified and records[0].reason == "Claude: tree"
    assert calls[0]["model"] == "claude-haiku-5-5"
    assert "temperature" not in calls[0]


@pytest.mark.parametrize("fake", [{"stop_reason": "refusal"}, {"error": RuntimeError("boom")}])
def test_claude_failure_falls_back_locally(monkeypatch, fake):
    verifier, _ = _verifier(monkeypatch, **fake)
    records, warning = asyncio.run(verifier.verify_with_warning([ITEM], "binary search tree"))
    assert "local text check" in warning
    assert records[0].reason.startswith("Perceptually")


def test_missing_key_makes_no_request(monkeypatch):
    verifier = ClaudeVerifier()
    monkeypatch.setattr(verifier, "_get_client", lambda key: pytest.fail("no client without a key"))
    records, warning = asyncio.run(verifier.verify_with_warning([ITEM], "binary search tree"))
    assert "no API key" in warning and len(records) == 1


def test_provider_choice():
    real, mock = FastVLMVerifier(), DefaultVLMVerifier()
    assert providers.select_verifier(real, None) is real
    assert providers.select_verifier(real, "gemini") is real
    assert isinstance(providers.select_verifier(real, "claude"), ClaudeVerifier)
    assert isinstance(providers.select_verifier(real, "none"), PerceptualVisualVerifier)
    # A mock server never reaches a cloud model.
    assert providers.select_verifier(mock, "claude") is mock


def test_system_info_lists_providers(client):
    options = {o["id"]: o for o in client.get("/api/v1/system/info").json()["ai_providers"]}
    assert set(options) == {"gemini", "claude", "hf_local", "none"}
    assert options["none"]["available"] and not options["claude"]["available"]


def test_claude_study_note(monkeypatch):
    moments = [StudyNoteMoment(video_title="L1", start_time=0, end_time=5, ocr_text="trees")]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    async def ok(self, key, content):
        return "# Trees"

    monkeypatch.setattr(ClaudeStudyNoteGenerator, "_generate_once", ok)
    result = asyncio.run(study_note_generator_for("claude").process("NB", moments))
    assert result.ai_generated and result.engine == "claude-haiku-5-5"

    async def boom(self, key, content):
        raise RuntimeError("boom")

    monkeypatch.setattr(ClaudeStudyNoteGenerator, "_generate_once", boom)
    result = asyncio.run(study_note_generator_for("claude").process("NB", moments))
    assert not result.ai_generated and "boom" in result.warning

    result = asyncio.run(study_note_generator_for("none").process("NB", moments))
    assert not result.ai_generated and "None" in result.warning


def test_rejected_key_is_named_in_the_warning(monkeypatch):
    class AuthenticationError(Exception):
        pass

    verifier, _ = _verifier(monkeypatch, error=AuthenticationError("401"))
    _, warning = asyncio.run(verifier.verify_with_warning([ITEM], "binary search tree"))
    assert "rejected the API key" in warning
