"""
Tests for Module 5: Dense Embedding Generator (Default and SentenceTransformerEmbedder).
"""
import os
from unittest.mock import MagicMock, patch
import numpy as np
import pytest

from app.pipeline.ingestion.embedder import (
    DefaultDenseEmbedder,
    SentenceTransformerEmbedder,
    _SENTENCE_TRANSFORMER_CACHE,
)
from app.pipeline.orchestrator import get_default_embedder_stage


@pytest.mark.anyio
async def test_default_embedder_deterministic():
    embedder = DefaultDenseEmbedder()
    res1 = await embedder.process(text="Convolutional neural network architecture", dimension=384)
    res2 = await embedder.process(text="Convolutional neural network architecture", dimension=384)

    assert res1.dimension == 384
    assert res1.target == "text"
    assert len(res1.embedding) == 384
    # Deterministic output
    assert res1.embedding == res2.embedding

    # Norm must be ~1.0
    vec = np.array(res1.embedding, dtype=np.float32)
    norm = float(np.linalg.norm(vec))
    assert abs(norm - 1.0) < 1e-4


@pytest.mark.anyio
async def test_sentence_transformer_mocked_execution():
    embedder = SentenceTransformerEmbedder(model_name="all-MiniLM-L6-v2")

    mock_model = MagicMock()
    # Mock encode returning 384-d normalized vector
    dummy_vec = np.ones(384, dtype=np.float32)
    dummy_vec = dummy_vec / np.linalg.norm(dummy_vec)
    mock_model.encode.return_value = dummy_vec

    with patch("app.pipeline.ingestion.embedder.get_sentence_transformer", return_value=mock_model):
        res = await embedder.process(text="ResNet skip connection diagram", dimension=384)
        assert res.dimension == 384
        assert res.target == "text"
        assert len(res.embedding) == 384
        mock_model.encode.assert_called_once_with(
            "ResNet skip connection diagram",
            convert_to_numpy=True,
            normalize_embeddings=True,
        )

        # Test empty text fallback (Q1 recommendation)
        mock_model.reset_mock()
        res_empty = await embedder.process(text="", dimension=384)
        mock_model.encode.assert_called_once_with(
            "Slide visual figure / diagram",
            convert_to_numpy=True,
            normalize_embeddings=True,
        )


@pytest.mark.anyio
async def test_sentence_transformer_missing_dependency():
    _SENTENCE_TRANSFORMER_CACHE.clear()
    with patch.dict("sys.modules", {"sentence_transformers": None}):
        with pytest.raises(ImportError, match="sentence-transformers is not installed"):
            from app.pipeline.ingestion.embedder import get_sentence_transformer
            get_sentence_transformer("all-MiniLM-L6-v2")


def test_orchestrator_embedder_env_flag(monkeypatch):
    monkeypatch.delenv("USE_REAL_EMBEDDER", raising=False)
    stage_default = get_default_embedder_stage()
    assert isinstance(stage_default, DefaultDenseEmbedder)

    monkeypatch.setenv("USE_REAL_EMBEDDER", "1")
    stage_real = get_default_embedder_stage()
    assert isinstance(stage_real, SentenceTransformerEmbedder)
