"""Extractors must not return built-in sample chart data unless a caller explicitly allows it."""

import pytest
from PIL import Image

from chart_processor.core.exceptions import ExtractionError
from chart_processor.modules.extractor.base import ALLOW_MOCK_ENV
from chart_processor.modules.extractor.engines import DePlotExtractor, QwenVLExtractor, SmolVLMExtractor

ENGINES = [QwenVLExtractor, SmolVLMExtractor, DePlotExtractor]


def _no_model(monkeypatch, engine_cls):
    # Simulate missing weights without touching the network or the HF cache.
    monkeypatch.setattr(engine_cls, "_load_engine", lambda self: None)


@pytest.mark.parametrize("engine_cls", ENGINES)
def test_missing_model_raises_without_opt_in(monkeypatch, engine_cls):
    monkeypatch.delenv(ALLOW_MOCK_ENV, raising=False)
    _no_model(monkeypatch, engine_cls)
    with pytest.raises(ExtractionError, match=ALLOW_MOCK_ENV):
        engine_cls(device="cpu").extract_chart_data(Image.new("RGB", (64, 64)), figure_id="f1")


@pytest.mark.parametrize("engine_cls", ENGINES)
def test_env_opt_in_returns_sample_output(monkeypatch, engine_cls):
    monkeypatch.setenv(ALLOW_MOCK_ENV, "1")
    _no_model(monkeypatch, engine_cls)
    data = engine_cls(device="cpu").extract_chart_data(Image.new("RGB", (64, 64)), figure_id="f1")
    assert data.semantic_summary


@pytest.mark.parametrize("engine_cls", ENGINES)
def test_offline_mode_opt_in_returns_sample_output(monkeypatch, engine_cls):
    monkeypatch.delenv(ALLOW_MOCK_ENV, raising=False)
    data = engine_cls(device="cpu", offline_mode=True).extract_chart_data(Image.new("RGB", (64, 64)), figure_id="f1")
    assert data.semantic_summary
