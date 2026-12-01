"""
Tests for Module 2: Automated Speech Recognition (ASR) Engine.
Validates Default mock engine, Faster-Whisper wrapper, device resolution,
and orchestrator environment flag wiring.
"""
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from app.schemas.pipeline import ASRResultRecord, TimedWordRecord
from app.pipeline.ingestion.asr import (
    DefaultASREngine,
    FasterWhisperASREngine,
    resolve_asr_device,
)
from app.pipeline.orchestrator import get_default_asr_stage


def test_default_asr_regression():
    """Verify Default mock ASR engine strictly satisfies schema invariants."""
    import asyncio
    engine = DefaultASREngine()
    result = asyncio.run(engine.process("mock_lecture.mp4"))

    assert isinstance(result, ASRResultRecord)
    assert len(result.full_transcript) > 0
    assert len(result.words) > 0
    for w in result.words:
        assert isinstance(w, TimedWordRecord)
        assert w.end >= w.start
        assert 0.0 <= w.confidence <= 1.0


def test_resolve_asr_device():
    """Verify device resolution and safe fallback to CPU."""
    assert resolve_asr_device("cpu") == "cpu"
    # Fallback to cpu when cuda is requested but torch cuda is unavailable
    assert resolve_asr_device("cuda") == "cpu"
    assert resolve_asr_device("gpu") == "cpu"


def test_faster_whisper_missing_import():
    """Verify clean ImportError raised when faster-whisper is not installed."""
    import asyncio
    engine = FasterWhisperASREngine()

    with patch.dict(sys.modules, {"faster_whisper": None}):
        with pytest.raises(ImportError) as exc_info:
            asyncio.run(engine.process("mock_audio.wav"))
        assert "faster-whisper is required" in str(exc_info.value)


def test_faster_whisper_mocked_transcription(tmp_path):
    """
    Mock faster_whisper WhisperModel to verify transcription output formatting,
    word-level timestamps, and language selection.
    """
    import asyncio

    dummy_mp4 = tmp_path / "lecture.mp4"
    dummy_mp4.write_bytes(b"dummy mp4 container")

    mock_word1 = MagicMock(word=" Residual", start=0.5, end=0.9, probability=0.98)
    mock_word2 = MagicMock(word=" learning", start=1.0, end=1.5, probability=0.96)
    mock_word3 = MagicMock(word=" framework.", start=1.6, end=2.2, probability=0.97)

    mock_segment = MagicMock(
        text="Residual learning framework.",
        words=[mock_word1, mock_word2, mock_word3],
    )
    mock_info = MagicMock(language="en")

    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([mock_segment], mock_info)

    engine = FasterWhisperASREngine(model_size="small", device="cpu")
    engine._model = mock_model  # bypass lazy import

    result = asyncio.run(engine.process(str(dummy_mp4), language="en"))

    assert isinstance(result, ASRResultRecord)
    assert result.full_transcript == "Residual learning framework."
    assert len(result.words) == 3

    assert result.words[0].word == "Residual"
    assert result.words[0].start == 0.5
    assert result.words[0].end == 0.9
    assert result.words[0].confidence == 0.98

    assert result.words[2].word == "framework."
    assert result.words[2].start == 1.6
    assert result.words[2].end == 2.2

    mock_model.transcribe.assert_called_once_with(
        str(dummy_mp4),
        word_timestamps=True,
        language="en",
        beam_size=1,
        vad_filter=True,
        condition_on_previous_text=True,
    )


def test_orchestrator_asr_env_flag():
    """Verify orchestrator dynamically switches ASR stage according to USE_REAL_ASR."""
    with patch.dict(os.environ, {"USE_REAL_ASR": "0"}):
        stage = get_default_asr_stage()
        assert isinstance(stage, DefaultASREngine)

    with patch.dict(os.environ, {"USE_REAL_ASR": "1"}):
        stage_real = get_default_asr_stage()
        assert isinstance(stage_real, FasterWhisperASREngine)


def test_default_asr_model_is_distil_for_english_and_small_otherwise(monkeypatch):
    from app.pipeline.ingestion.asr import FasterWhisperASREngine, default_asr_model

    monkeypatch.delenv("ASR_MODEL", raising=False)
    monkeypatch.delenv("ASR_LANGUAGE", raising=False)
    assert default_asr_model() == "distil-small.en"  # ASR_LANGUAGE defaults to en
    assert FasterWhisperASREngine(device="cpu")._model_size == "distil-small.en"

    monkeypatch.setenv("ASR_LANGUAGE", "vi")
    assert default_asr_model() == "small"  # distil-small.en only knows English
    monkeypatch.setenv("ASR_LANGUAGE", "auto")
    assert default_asr_model() == "small"

    monkeypatch.setenv("ASR_MODEL", "")  # docker-compose passes an empty value when unset
    monkeypatch.setenv("ASR_LANGUAGE", "en")
    assert FasterWhisperASREngine(device="cpu")._model_size == "distil-small.en"

    monkeypatch.setenv("ASR_MODEL", "base.en")
    assert FasterWhisperASREngine(device="cpu")._model_size == "base.en"


def test_distil_models_decode_without_previous_text_prompt(monkeypatch):
    """Distil-Whisper skips passages when prompted with the previous window's text."""
    from app.pipeline.ingestion.asr import condition_on_previous_text

    monkeypatch.delenv("ASR_CONDITION_ON_PREVIOUS_TEXT", raising=False)
    assert condition_on_previous_text("distil-small.en") is False
    assert condition_on_previous_text("small") is True
    assert condition_on_previous_text("small.en") is True

    monkeypatch.setenv("ASR_CONDITION_ON_PREVIOUS_TEXT", "1")
    assert condition_on_previous_text("distil-small.en") is True
    monkeypatch.setenv("ASR_CONDITION_ON_PREVIOUS_TEXT", "0")
    assert condition_on_previous_text("small") is False
