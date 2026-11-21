"""
Tests for Module 5: Dense Embedding Generator (DefaultDenseEmbedder, SentenceTransformerEmbedder, and SigLIP2DenseEmbedder).
"""
import os
from unittest.mock import MagicMock, patch, AsyncMock
import numpy as np
import pytest

from app.pipeline.ingestion.embedder import (
    DefaultDenseEmbedder,
    SentenceTransformerEmbedder,
    SigLIP2DenseEmbedder,
    _SENTENCE_TRANSFORMER_CACHE,
    _SIGLIP2_CACHE,
)
from app.pipeline.orchestrator import get_default_embedder_stage


@pytest.mark.anyio
async def test_default_embedder_deterministic_768d():
    embedder = DefaultDenseEmbedder(dimension=768)
    assert embedder.dimension == 768

    res1 = await embedder.process(text="Convolutional neural network architecture", dimension=768)
    res2 = await embedder.process(text="Convolutional neural network architecture", dimension=768)

    assert res1.dimension == 768
    assert res1.target == "text"
    assert len(res1.embedding) == 768
    # Deterministic output
    assert res1.embedding == res2.embedding

    # Norm must be ~1.0
    vec = np.array(res1.embedding, dtype=np.float32)
    norm = float(np.linalg.norm(vec))
    assert abs(norm - 1.0) < 1e-4


@pytest.mark.anyio
async def test_sentence_transformer_mocked_execution():
    embedder = SentenceTransformerEmbedder(model_name="all-MiniLM-L6-v2")
    assert embedder.dimension == 384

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

        # Test empty text fallback
        mock_model.reset_mock()
        res_empty = await embedder.process(text="", dimension=384)
        mock_model.encode.assert_called_once_with(
            "Slide visual figure / diagram",
            convert_to_numpy=True,
            normalize_embeddings=True,
        )


@pytest.mark.anyio
async def test_siglip2_embedder_multimodal_fusion(tmp_path):
    """Verify that SigLIP 2 embeds both keyframe image and text into a 768-d fused vector."""
    torch = pytest.importorskip("torch")
    embedder = SigLIP2DenseEmbedder(model_name="google/siglip2-base-patch16-224")
    assert embedder.dimension == 768

    from PIL import Image as PILImage
    kf_file = tmp_path / "slide_001.png"
    PILImage.new("RGB", (1, 1), color="black").save(kf_file, format="PNG")

    mock_model = MagicMock()
    mock_processor = MagicMock()

    # Mock 768-d image features
    img_tensor = torch.zeros((1, 768), dtype=torch.float32)
    img_tensor[0, 0] = 1.0  # unit vector along dim 0
    mock_model.get_image_features.return_value = img_tensor

    # Mock 768-d text features
    txt_tensor = torch.zeros((1, 768), dtype=torch.float32)
    txt_tensor[0, 1] = 1.0  # unit vector along dim 1
    mock_model.get_text_features.return_value = txt_tensor

    mock_processor.return_value = {"input_ids": torch.tensor([[1, 2, 3]])}

    with patch(
        "app.pipeline.ingestion.embedder.get_siglip2",
        return_value=(mock_model, mock_processor, "cpu", torch.float32),
    ):
        # 1. Multimodal fusion (both text and image provided)
        res = await embedder.process(
            text="Residual connections architecture",
            image=str(kf_file),
            dimension=768,
        )
        assert res.dimension == 768
        assert res.target == "multimodal"
        assert len(res.embedding) == 768
        # Norm of fused vector must be 1.0
        vec = np.array(res.embedding, dtype=np.float32)
        assert abs(float(np.linalg.norm(vec)) - 1.0) < 1e-4

        # 2. Text-only encoding (query path)
        res_text = await embedder.process(
            text="Residual connections architecture",
            dimension=768,
        )
        assert res_text.dimension == 768
        assert res_text.target == "text"
        assert len(res_text.embedding) == 768


@pytest.mark.anyio
async def test_siglip2_embedder_with_base_model_output(tmp_path):
    """Verify that SigLIP 2 correctly handles BaseModelOutputWithPooling from HuggingFace."""
    torch = pytest.importorskip("torch")
    embedder = SigLIP2DenseEmbedder(model_name="google/siglip2-base-patch16-224")

    from PIL import Image as PILImage
    kf_file = tmp_path / "slide_hf.png"
    PILImage.new("RGB", (1, 1), color="black").save(kf_file, format="PNG")

    mock_model = MagicMock()
    mock_processor = MagicMock()

    img_tensor = torch.zeros((1, 768), dtype=torch.float32)
    img_tensor[0, 0] = 1.0
    mock_img_output = MagicMock(pooler_output=img_tensor, last_hidden_state=None)
    mock_model.get_image_features.return_value = mock_img_output

    txt_tensor = torch.zeros((1, 768), dtype=torch.float32)
    txt_tensor[0, 1] = 1.0
    mock_txt_output = MagicMock(pooler_output=txt_tensor, last_hidden_state=None)
    mock_model.get_text_features.return_value = mock_txt_output

    mock_processor.return_value = {"input_ids": torch.tensor([[1, 2, 3]])}

    with patch(
        "app.pipeline.ingestion.embedder.get_siglip2",
        return_value=(mock_model, mock_processor, "cpu", torch.float32),
    ):
        res = await embedder.process(
            text="Testing HF model output wrapper",
            image=str(kf_file),
            dimension=768,
        )
        assert res.dimension == 768
        assert res.target == "multimodal"
        assert len(res.embedding) == 768
        vec = np.array(res.embedding, dtype=np.float32)
        assert abs(float(np.linalg.norm(vec)) - 1.0) < 1e-4


@pytest.mark.anyio
async def test_siglip2_embedder_truncation_on_long_text():
    """Verify that SigLIP 2 safely truncates long lecture transcripts (>64 tokens)."""
    torch = pytest.importorskip("torch")
    embedder = SigLIP2DenseEmbedder(model_name="google/siglip2-base-patch16-224")

    mock_model = MagicMock()
    mock_model.config.text_config.max_position_embeddings = 64
    mock_processor = MagicMock()

    txt_tensor = torch.zeros((1, 768), dtype=torch.float32)
    txt_tensor[0, 0] = 1.0
    mock_model.get_text_features.return_value = txt_tensor
    mock_processor.return_value = {"input_ids": torch.tensor([[1] * 64])}

    long_transcript = " ".join(["word"] * 450)

    with patch(
        "app.pipeline.ingestion.embedder.get_siglip2",
        return_value=(mock_model, mock_processor, "cpu", torch.float32),
    ):
        res = await embedder.process(text=long_transcript, dimension=768)
        assert res.dimension == 768
        assert res.target == "text"

        assert mock_processor.call_count >= 1
        call_kwargs = mock_processor.call_args[1]
        assert call_kwargs["truncation"] is True
        assert call_kwargs["max_length"] == 64
        assert call_kwargs["padding"] == "max_length"
        chunks_sent = call_kwargs["text"]
        assert len(chunks_sent) > 1
        for chk in chunks_sent:
            assert len(chk.split()) <= 40


@pytest.mark.anyio
async def test_siglip2_embedder_ocr_weighted_mean_pooling(tmp_path):
    """Verify that SigLIP 2 chunks and weights OCR (60%) over ASR (40%) speech."""
    torch = pytest.importorskip("torch")
    from app.pipeline.ingestion.embedder import _chunk_text

    # 1. Test chunking utility directly
    words_100 = " ".join([f"term_{i}" for i in range(100)])
    chunks = _chunk_text(words_100, max_words=40, overlap=10)
    assert len(chunks) == 4
    assert len(chunks[0].split()) == 40

    # 2. Test embedder with ocr_text and asr_text
    embedder = SigLIP2DenseEmbedder(model_name="google/siglip2-base-patch16-224")

    mock_model = MagicMock()
    mock_model.config.text_config.max_position_embeddings = 64
    mock_processor = MagicMock()

    # Create dummy outputs for batch chunks
    def fake_text_features(**kwargs):
        input_ids = kwargs.get("input_ids", torch.tensor([[1]]))
        batch_size = input_ids.shape[0] if hasattr(input_ids, "shape") else 1
        tensor = torch.zeros((batch_size, 768), dtype=torch.float32)
        tensor[:, 0] = 1.0
        return tensor

    mock_model.get_text_features.side_effect = fake_text_features
    mock_processor.side_effect = lambda text, **kw: {"input_ids": torch.zeros((len(text), 64), dtype=torch.long)}

    with patch(
        "app.pipeline.ingestion.embedder.get_siglip2",
        return_value=(mock_model, mock_processor, "cpu", torch.float32),
    ):
        long_ocr = "Slide Title: " + " ".join(["neural"] * 60)
        long_asr = "Speaker discussion: " + " ".join(["gradient"] * 120)

        res = await embedder.process(
            text=f"{long_ocr} {long_asr}",
            dimension=768,
            ocr_text=long_ocr,
            asr_text=long_asr,
        )
        assert res.dimension == 768
        assert res.target == "text"
        vec = np.array(res.embedding, dtype=np.float32)
        assert abs(float(np.linalg.norm(vec)) - 1.0) < 1e-4


@pytest.mark.anyio
async def test_siglip2_embedder_fallback_on_error():
    """Verify graceful fallback to DefaultDenseEmbedder when model loading fails."""
    mock_fallback = AsyncMock()
    mock_fallback.process.return_value = MagicMock(
        dimension=768,
        embedding=[0.0] * 768,
        target="text",
    )
    mock_fallback.name = "mock_fallback"

    embedder = SigLIP2DenseEmbedder(
        model_name="nonexistent-model",
        fallback=mock_fallback,
    )

    with patch("app.pipeline.ingestion.embedder.get_siglip2", side_effect=Exception("Network error")):
        res = await embedder.process(text="test query", dimension=768)
        mock_fallback.process.assert_called_once_with(text="test query", image=None, dimension=768)


def test_orchestrator_embedder_env_flag(monkeypatch):
    monkeypatch.delenv("USE_REAL_EMBEDDER", raising=False)
    stage_default = get_default_embedder_stage()
    assert isinstance(stage_default, DefaultDenseEmbedder)
    assert stage_default.dimension == 768

    monkeypatch.setenv("USE_REAL_EMBEDDER", "1")
    stage_real = get_default_embedder_stage()
    assert isinstance(stage_real, SigLIP2DenseEmbedder)
    assert stage_real.dimension == 768
