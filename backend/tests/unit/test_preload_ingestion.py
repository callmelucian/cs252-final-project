"""Startup preload of the OCR and ASR models (preload_ingestion_models)."""
from types import SimpleNamespace
from unittest.mock import patch

from app.core.hardware import default_effort, thread_budget
from app.pipeline.ingestion.asr import DefaultASREngine, FasterWhisperASREngine
from app.pipeline.ingestion.ocr import DefaultOCREngine, PPStructureV3OCREngine, _PPStructureV3Singleton
from app.pipeline.orchestrator import preload_ingestion_models


def test_preload_loads_real_ocr_and_asr_with_default_effort_threads(monkeypatch):
    monkeypatch.delenv("PRELOAD_INGESTION_MODELS", raising=False)
    asr = FasterWhisperASREngine(device="cpu")
    orch = SimpleNamespace(ocr=PPStructureV3OCREngine(formula_model="S", device="cpu"), asr=asr)
    budget = thread_budget(default_effort())

    with patch.object(_PPStructureV3Singleton, "get_engine") as get_engine, \
         patch.object(FasterWhisperASREngine, "_ensure_model") as ensure_model:
        assert preload_ingestion_models(orch) == ["ocr", "asr"]

    # Same thread counts a default-effort job asks for, so its first use does not reload.
    get_engine.assert_called_once_with(formula_model="S", device="cpu", cpu_threads=budget.ocr)
    ensure_model.assert_called_once_with(budget.asr)


def test_preload_skips_mock_engines_and_can_be_disabled(monkeypatch):
    orch = SimpleNamespace(ocr=DefaultOCREngine(), asr=DefaultASREngine())
    assert preload_ingestion_models(orch) == []

    monkeypatch.setenv("PRELOAD_INGESTION_MODELS", "0")
    real = SimpleNamespace(ocr=PPStructureV3OCREngine(), asr=FasterWhisperASREngine(device="cpu"))
    with patch.object(_PPStructureV3Singleton, "get_engine") as get_engine:
        assert preload_ingestion_models(real) == []
    get_engine.assert_not_called()


def test_preload_failure_does_not_stop_the_other_model(monkeypatch):
    monkeypatch.delenv("PRELOAD_INGESTION_MODELS", raising=False)
    orch = SimpleNamespace(ocr=PPStructureV3OCREngine(), asr=FasterWhisperASREngine(device="cpu"))
    with patch.object(_PPStructureV3Singleton, "get_engine", side_effect=ImportError("no paddle")), \
         patch.object(FasterWhisperASREngine, "_ensure_model"):
        assert preload_ingestion_models(orch) == ["asr"]
