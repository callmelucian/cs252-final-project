"""GeminiStudyNoteGenerator ladder/fallback logic. The model call is faked: no network, no quota used."""
import asyncio

import pytest

pytest.importorskip("google.genai")

from app.pipeline.notes.study_note import GeminiStudyNoteGenerator, StudyNoteMoment
from app.pipeline.retrieval.verifier import FastVLMVerifier

MOMENTS = [StudyNoteMoment(video_title="L1", start_time=0, end_time=30, ocr_text="Backprop", asr_text="chain rule")]


@pytest.fixture(autouse=True)
def fake_env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("GEMINI_MODELS", "model-a,model-b")
    monkeypatch.setenv("STUDY_NOTE_MAX_IMAGES", "0")
    monkeypatch.setattr(FastVLMVerifier, "_cooldowns", {})


def test_climbs_ladder_after_quota_error(monkeypatch):
    calls = []

    async def fake_generate(self, client, model, contents, config):
        calls.append(model)
        if model == "model-a":
            raise RuntimeError("429 RESOURCE_EXHAUSTED retryDelay: '30s'")
        return "```markdown\n# Backprop\nnote\n```"

    monkeypatch.setattr(GeminiStudyNoteGenerator, "_generate_once", fake_generate)
    result = asyncio.run(GeminiStudyNoteGenerator().process("NB", MOMENTS))
    assert calls == ["model-a", "model-b"]
    assert result.ai_generated is True
    assert result.engine == "model-b"
    assert result.markdown == "# Backprop\nnote\n"
    assert result.warning is None
    # model-a is now paused: the next note goes straight to model-b (no wasted request).
    calls.clear()
    asyncio.run(GeminiStudyNoteGenerator().process("NB", MOMENTS))
    assert calls == ["model-b"]


def test_falls_back_to_outline_when_every_model_fails(monkeypatch):
    async def failing(self, client, model, contents, config):
        raise RuntimeError("503 UNAVAILABLE")

    monkeypatch.setattr(GeminiStudyNoteGenerator, "_generate_once", failing)
    result = asyncio.run(GeminiStudyNoteGenerator().process("NB", MOMENTS))
    assert result.ai_generated is False
    assert result.engine == "offline-outline"
    assert "every Gemini model failed" in result.warning
    assert "Backprop" in result.markdown
