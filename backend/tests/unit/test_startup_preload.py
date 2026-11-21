"""Item 1: SigLIP2 is loaded once at server start when USE_REAL_EMBEDDER=1, and never when it is 0."""
from fastapi.testclient import TestClient

import app.pipeline.ingestion.embedder as embedder_mod
from app.pipeline.ingestion.embedder import SigLIP2DenseEmbedder
from app.pipeline.orchestrator import default_orchestrator, preload_models, PipelineOrchestrator
from main import app


def _count_loads(monkeypatch):
    calls = []
    monkeypatch.setattr(embedder_mod, "get_siglip2", lambda name="x": calls.append(name) or ("m", "p", "cpu", None))
    return calls


def test_startup_preloads_siglip2_and_orchestrator_reuses_it(monkeypatch):
    monkeypatch.setenv("USE_REAL_EMBEDDER", "1")
    calls = _count_loads(monkeypatch)
    with TestClient(app) as client:  # `with` runs the lifespan startup hook
        assert client.get("/api/v1/health").status_code == 200
    assert len(calls) == 1
    assert isinstance(default_orchestrator.embedder, SigLIP2DenseEmbedder)
    assert calls[0] == default_orchestrator.embedder.model_name


def test_startup_keeps_an_injected_siglip2_instance(monkeypatch):
    monkeypatch.setenv("USE_REAL_EMBEDDER", "1")
    _count_loads(monkeypatch)
    emb = SigLIP2DenseEmbedder(model_name="custom/siglip")
    orch = PipelineOrchestrator(embedder=emb)
    assert preload_models(orch) is True
    assert orch.embedder is emb


def test_startup_skips_preload_when_flag_off(monkeypatch):
    monkeypatch.setenv("USE_REAL_EMBEDDER", "0")
    calls = _count_loads(monkeypatch)
    before = default_orchestrator.embedder
    with TestClient(app):
        pass
    assert calls == []
    assert default_orchestrator.embedder is before
    assert not isinstance(before, SigLIP2DenseEmbedder)


def test_startup_survives_a_failed_preload(monkeypatch):
    monkeypatch.setenv("USE_REAL_EMBEDDER", "1")

    def boom(name="x"):
        raise ImportError("transformers missing")

    monkeypatch.setattr(embedder_mod, "get_siglip2", boom)
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
