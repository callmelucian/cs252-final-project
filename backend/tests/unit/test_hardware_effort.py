"""Hardware effort levels: predefined CPU-thread budgets applied to the ingestion engines."""
import asyncio
import sys
import types

import pytest

from app.core import hardware as hw
from app.core.hardware import EffortLevel, thread_budget


@pytest.mark.parametrize("cores, level, expected", [
    # total = round(cores * share); ASR gets 40 % (>= 1); the rest goes to OCR / embedding / video.
    (12, "low", dict(total=3, asr=1, ocr=2, embed=2, video=2)),
    (12, "balanced", dict(total=6, asr=2, ocr=4, embed=4, video=4)),
    (12, "high", dict(total=9, asr=4, ocr=5, embed=5, video=5)),
    (12, "max", dict(total=12, asr=5, ocr=7, embed=7, video=7)),
    (8, "balanced", dict(total=4, asr=2, ocr=2, embed=2, video=2)),
    (1, "max", dict(total=1, asr=1, ocr=1, embed=1, video=1)),
])
def test_thread_budgets(cores, level, expected):
    assert thread_budget(level, cores).as_dict() == expected


def test_levels_use_more_threads_as_they_go_up():
    totals = [b.total for b in hw.all_budgets(cores=16)]
    assert totals == sorted(totals) and totals[-1] == 16


def test_default_and_parsing(monkeypatch):
    monkeypatch.delenv("HARDWARE_EFFORT", raising=False)
    assert hw.default_effort() is EffortLevel.BALANCED
    monkeypatch.setenv("HARDWARE_EFFORT", "high")
    assert hw.parse_effort(None) is EffortLevel.HIGH  # unset on the job -> server default
    assert hw.parse_effort("LOW") is EffortLevel.LOW
    assert hw.parse_effort("turbo") is EffortLevel.HIGH
    monkeypatch.setenv("HARDWARE_EFFORT", "nonsense")
    assert hw.default_effort() is EffortLevel.BALANCED


def test_cpu_count_override(monkeypatch):
    monkeypatch.setenv("HARDWARE_CPU_COUNT", "6")
    assert hw.cpu_count() == 6
    assert thread_budget("max").total == 6


def test_apply_process_wide_sets_torch_and_opencv(monkeypatch):
    cv2 = pytest.importorskip("cv2")
    calls = []
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(set_num_threads=calls.append))
    before = cv2.getNumThreads()
    try:
        hw.apply_process_wide(thread_budget("low", cores=12))
        assert calls == [2] and cv2.getNumThreads() == 2
    finally:
        cv2.setNumThreads(before)


def test_faster_whisper_reloads_only_when_cpu_threads_change(monkeypatch):
    from app.pipeline.ingestion.asr import FasterWhisperASREngine

    created = []

    class FakeWhisper:
        def __init__(self, size, **kwargs):
            created.append(kwargs.get("cpu_threads"))

        def transcribe(self, *a, **k):
            return iter([]), types.SimpleNamespace(duration=0.0)

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeWhisper))
    engine = FasterWhisperASREngine(model_size="tiny", device="cpu")
    for threads in (2, 2, None, 4):
        asyncio.run(engine.process("a.wav", cpu_threads=threads))
    assert created == [2, 4]


def test_ppstructure_reloads_only_when_cpu_threads_change(monkeypatch):
    from app.pipeline.ingestion.ocr import _PPStructureV3Singleton as S

    created = []

    class FakePPStructureV3:
        def __init__(self, **kwargs):
            created.append(kwargs.get("cpu_threads"))

    monkeypatch.setitem(sys.modules, "paddleocr", types.SimpleNamespace(PPStructureV3=FakePPStructureV3))
    monkeypatch.setenv("OCR_DEVICE", "cpu")
    for attr in ("_engine", "_loaded_formula_model", "_loaded_device", "_loaded_cpu_threads"):
        monkeypatch.setattr(S, attr, None)
    monkeypatch.setattr(S, "_cache", type(S._cache)())
    first = S.get_engine(cpu_threads=3)
    assert S.get_engine(cpu_threads=3) is first
    assert S.get_engine() is first  # unknown thread count never forces a reload
    assert S.get_engine(cpu_threads=5) is not first
    assert created == [3, 5]
