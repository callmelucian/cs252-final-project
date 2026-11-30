"""
Abstract base class and implementations for Module 5: Dense Embedding Generator.
Includes DefaultDenseEmbedder, SentenceTransformerEmbedder, and SigLIP2DenseEmbedder.
"""
from __future__ import annotations

import logging
import os
import threading
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

import numpy as np

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import DenseEmbeddingRecord

logger = logging.getLogger(__name__)


class BaseDenseEmbedder(BasePipelineStage, ABC):
    """Contract: text/image -> DenseEmbeddingRecord with L2-normalized float32 vector."""

    @property
    def name(self) -> str:
        return "dense_embedder"

    @property
    def dimension(self) -> int:
        return 768

    @abstractmethod
    async def process(
        self,
        text: Optional[str] = None,
        image: Optional[Union[str, Path, np.ndarray, Any]] = None,
        dimension: int = 768,
        ocr_text: Optional[str] = None,
        asr_text: Optional[str] = None,
    ) -> DenseEmbeddingRecord:
        pass

    def fuse_components(
        self,
        image_vec: Optional[Sequence[float]],
        text_vec: Optional[Sequence[float]],
    ) -> Optional[np.ndarray]:
        """
        Combine a slide's separately computed image vector (process(image=...)) and text
        vector (process(text=..., ocr_text=..., asr_text=...)) into the vector a single
        process(text, image, ...) call would return. Progressive indexing encodes the
        image once and re-encodes only the text as OCR/ASR results arrive.

        Default: SigLIP2's balanced fusion, normalize((v_img + v_txt) / 2).
        """
        return fuse_unit_vectors(image_vec, text_vec)


def _unit(vec: Sequence[float]) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    return arr / norm if norm > 0 else arr


def fuse_unit_vectors(
    image_vec: Optional[Sequence[float]],
    text_vec: Optional[Sequence[float]],
) -> Optional[np.ndarray]:
    """normalize((img + txt) / 2) when both exist, else whichever exists (normalized), else None."""
    if image_vec is not None and text_vec is not None:
        return _unit((np.asarray(image_vec, dtype=np.float32) + np.asarray(text_vec, dtype=np.float32)) / 2.0)
    if image_vec is not None:
        return _unit(image_vec)
    if text_vec is not None:
        return _unit(text_vec)
    return None


class _TextFirstFusion:
    """Fusion for embedders whose combined call ignores the image when text is given."""

    def fuse_components(self, image_vec, text_vec):
        if text_vec is not None:
            return _unit(text_vec)
        if image_vec is not None:
            return _unit(image_vec)
        return None


class DefaultDenseEmbedder(_TextFirstFusion, BaseDenseEmbedder):
    """
    Default deterministic dense embedder.
    Computes L2-normalized semantic vectors (default 768-d).
    Teammates can swap this with SigLIP 2 or sentence-transformers.
    """

    def __init__(self, dimension: int = 768):
        self._dim = dimension

    @property
    def dimension(self) -> int:
        return self._dim

    async def process(
        self,
        text: Optional[str] = None,
        image: Optional[Union[str, Path, np.ndarray, Any]] = None,
        dimension: Optional[int] = None,
        ocr_text: Optional[str] = None,
        asr_text: Optional[str] = None,
    ) -> DenseEmbeddingRecord:
        dim = dimension or self._dim
        seed = 42
        if text:
            seed = sum(ord(c) for c in text[:100]) % 10000
        elif image is not None:
            if isinstance(image, (str, Path)):
                seed = sum(ord(c) for c in str(image)[-50:]) % 10000
            elif isinstance(image, np.ndarray):
                seed = int(np.sum(image[:10, :10])) % 10000

        rng = np.random.RandomState(seed)
        raw_vec = rng.randn(dim).astype(np.float32)
        norm = float(np.linalg.norm(raw_vec))
        if norm > 0:
            unit_vec = raw_vec / norm
        else:
            unit_vec = raw_vec

        target = "multimodal" if text and image is not None else ("text" if text else "visual")
        return DenseEmbeddingRecord(
            embedding=unit_vec.tolist(),
            dimension=dim,
            target=target,
        )


_SENTENCE_TRANSFORMER_CACHE: Dict[str, Any] = {}


def get_sentence_transformer(model_name: str = "all-MiniLM-L6-v2") -> Any:
    """
    Process-level singleton cache for SentenceTransformer models.
    Avoids re-loading model weights across calls.
    """
    if model_name not in _SENTENCE_TRANSFORMER_CACHE:
        try:
            from sentence_transformers import SentenceTransformer
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
            _SENTENCE_TRANSFORMER_CACHE[model_name] = SentenceTransformer(model_name, device=device)
        except ImportError as exc:
            raise ImportError(
                "sentence-transformers is not installed. Run 'pip install sentence-transformers'."
            ) from exc
    return _SENTENCE_TRANSFORMER_CACHE[model_name]


class SentenceTransformerEmbedder(_TextFirstFusion, BaseDenseEmbedder):
    """
    Dense Embedder using HuggingFace sentence-transformers.
    Default model: 'all-MiniLM-L6-v2' (384-dimensional, L2-normalized).
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name

    @property
    def dimension(self) -> int:
        return 384

    async def process(
        self,
        text: Optional[str] = None,
        image: Optional[Union[str, Path, np.ndarray, Any]] = None,
        dimension: int = 384,
        ocr_text: Optional[str] = None,
        asr_text: Optional[str] = None,
    ) -> DenseEmbeddingRecord:
        target = "text" if text is not None else "visual"

        # Fallback: if text is empty or whitespace, inject fallback text
        clean_text = (text or "").strip()
        if not clean_text:
            clean_text = "Slide visual figure / diagram"

        model = get_sentence_transformer(self.model_name)
        vec = model.encode(clean_text, convert_to_numpy=True, normalize_embeddings=True)

        if not isinstance(vec, np.ndarray):
            vec = np.array(vec, dtype=np.float32)
        else:
            vec = vec.astype(np.float32)

        # Dimension adaptation if requested dimension differs from native model dimension
        if len(vec) != dimension:
            if len(vec) > dimension:
                vec = vec[:dimension]
            else:
                pad = np.zeros(dimension - len(vec), dtype=np.float32)
                vec = np.concatenate([vec, pad])
            norm = float(np.linalg.norm(vec))
            if norm > 0:
                vec = vec / norm

        return DenseEmbeddingRecord(
            embedding=vec.tolist(),
            dimension=dimension,
            target=target,
        )


_SIGLIP2_CACHE: Dict[str, Any] = {}
# Concurrent ingestion jobs / searches must not load the same model twice at once.
_SIGLIP2_LOAD_LOCK = threading.Lock()


def get_siglip2(model_name: str = "google/siglip2-base-patch16-224") -> Any:
    """
    Process-level singleton cache for SigLIP 2 model and processor.
    Avoids re-loading ~86M parameters on every slide.
    """
    if model_name in _SIGLIP2_CACHE:
        return _SIGLIP2_CACHE[model_name]
    with _SIGLIP2_LOAD_LOCK:
        return _load_siglip2_locked(model_name)


def _load_siglip2_locked(model_name: str) -> Any:
    if model_name not in _SIGLIP2_CACHE:
        try:
            from transformers import AutoModel, AutoProcessor
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
            dtype = torch.float16 if device == "cuda" else torch.float32

            logger.info("Initializing SigLIP 2 model '%s' on device '%s'...", model_name, device)
            processor = AutoProcessor.from_pretrained(model_name)
            model = AutoModel.from_pretrained(model_name, torch_dtype=dtype).to(device).eval()
            _SIGLIP2_CACHE[model_name] = (model, processor, device, dtype)
        except Exception as exc:
            logger.warning("Could not load SigLIP 2 model '%s': %s", model_name, exc)
            raise ImportError(f"SigLIP 2 model '{model_name}' could not be loaded: {exc}") from exc
    return _SIGLIP2_CACHE[model_name]


def _extract_feature_tensor(feats: Any) -> Any:
    """
    Extract 2D feature tensor [batch, dim] from model outputs.
    HuggingFace Siglip2Model returns BaseModelOutputWithPooling where
    the pooled projection is stored in 'pooler_output'.
    """
    if hasattr(feats, "pooler_output") and feats.pooler_output is not None:
        return feats.pooler_output
    if hasattr(feats, "last_hidden_state") and feats.last_hidden_state is not None:
        return feats.last_hidden_state[:, -1, :]
    if isinstance(feats, (list, tuple)):
        return feats[0]
    return feats


def _chunk_text(text: str, max_words: int = 40, overlap: int = 10) -> List[str]:
    """Split text into overlapping chunks of <= max_words to fit within position embeddings."""
    words = text.split()
    if not words:
        return []
    if len(words) <= max_words:
        return [text]
    chunks: List[str] = []
    step = max(1, max_words - overlap)
    for i in range(0, len(words), step):
        c = " ".join(words[i : i + max_words]).strip()
        if c:
            chunks.append(c)
    return chunks


class SigLIP2DenseEmbedder(BaseDenseEmbedder):
    """
    Production Module 5: Vision-Language Dense Embedder using Google SigLIP 2.
    Embeds text (queries, slide transcripts) and images (slide keyframes)
    into a shared 768-dimensional L2-normalized vector space.

    Supports:
    1. Text-only encoding (natural language search queries).
    2. Image-only encoding (visual keyframe representations).
    3. Multimodal slide fusion: balanced symmetric average of visual keyframe
       and text transcripts: (v_img + v_txt) / ||v_img + v_txt||_2.
    4. OCR-Weighted Mean Pooling: splits slide OCR text and ASR speech transcripts
       into sliding-window chunks, encodes in parallel batches, and weights OCR keywords
       (0.6) over spoken speech (0.4) to prevent semantic dilution.
    """

    def __init__(
        self,
        model_name: str = "google/siglip2-base-patch16-224",
        fallback: Optional[BaseDenseEmbedder] = None,
    ):
        self.model_name = model_name
        self.fallback = fallback or DefaultDenseEmbedder(dimension=768)

    @property
    def dimension(self) -> int:
        return 768

    def load(self) -> None:
        """Load the model + processor into the process-wide cache now (blocking, ~45 s on CPU)."""
        get_siglip2(self.model_name)

    async def process(
        self,
        text: Optional[str] = None,
        image: Optional[Union[str, Path, np.ndarray, Any]] = None,
        dimension: int = 768,
        ocr_text: Optional[str] = None,
        asr_text: Optional[str] = None,
    ) -> DenseEmbeddingRecord:
        try:
            import torch
            from PIL import Image as PILImage

            model, processor, device, dtype = get_siglip2(self.model_name)
        except Exception as exc:
            logger.warning("SigLIP 2 runtime unavailable (%s). Falling back to %s.", exc, self.fallback.name)
            extra_kwargs = {}
            if ocr_text is not None:
                extra_kwargs["ocr_text"] = ocr_text
            if asr_text is not None:
                extra_kwargs["asr_text"] = asr_text
            return await self.fallback.process(
                text=text,
                image=image,
                dimension=dimension,
                **extra_kwargs,
            )

        img_vec: Optional[np.ndarray] = None
        txt_vec: Optional[np.ndarray] = None

        # 1. Image Encoding (if image provided and valid)
        if image is not None:
            try:
                pil_img: Optional[PILImage.Image] = None
                if isinstance(image, (str, Path)):
                    img_path = Path(image)
                    if img_path.exists():
                        pil_img = PILImage.open(img_path).convert("RGB")
                elif isinstance(image, np.ndarray):
                    if len(image.shape) == 3 and image.shape[2] == 3:
                        # Convert BGR (OpenCV) to RGB
                        pil_img = PILImage.fromarray(image[:, :, ::-1]).convert("RGB")
                    else:
                        pil_img = PILImage.fromarray(image).convert("RGB")
                elif hasattr(image, "convert"):
                    pil_img = image.convert("RGB")

                if pil_img is not None:
                    inputs = processor(images=[pil_img], return_tensors="pt")
                    if hasattr(inputs, "to"):
                        inputs = inputs.to(device)
                    if dtype == torch.float16:
                        inputs = {
                            k: v.to(dtype) if torch.is_floating_point(v) else v
                            for k, v in inputs.items()
                        }
                    with torch.no_grad():
                        feats = model.get_image_features(**inputs)
                        tensor = _extract_feature_tensor(feats)
                        tensor = tensor / tensor.norm(p=2, dim=-1, keepdim=True)
                    img_vec = tensor[0].cpu().float().numpy()
            except Exception as img_exc:
                logger.warning("Failed to encode keyframe image with SigLIP 2: %s", img_exc)
                img_vec = None

        # 2. Text Encoding (OCR-Weighted Mean Pooling across Chunks)
        clean_text = (text or "").strip()
        clean_ocr = (ocr_text or "").strip()
        clean_asr = (asr_text or "").strip()

        max_pos = 64
        if hasattr(model, "config") and hasattr(model.config, "text_config"):
            max_pos = getattr(model.config.text_config, "max_position_embeddings", 64)
        elif hasattr(model, "config"):
            max_pos = getattr(model.config, "max_position_embeddings", 64)

        def _encode_text_chunks(chunks: List[str]) -> Optional[np.ndarray]:
            if not chunks:
                return None
            inputs = processor(
                text=chunks,
                padding="max_length",
                truncation=True,
                max_length=max_pos,
                return_tensors="pt",
            )
            if hasattr(inputs, "to"):
                inputs = inputs.to(device)
            with torch.no_grad():
                feats = model.get_text_features(**inputs)
                tensor = _extract_feature_tensor(feats)
                tensor = tensor / tensor.norm(p=2, dim=-1, keepdim=True)
                mean_tensor = tensor.mean(dim=0, keepdim=True)
                mean_tensor = mean_tensor / mean_tensor.norm(p=2, dim=-1, keepdim=True)
            return mean_tensor[0].cpu().float().numpy()

        # If separate OCR and ASR texts are available, apply OCR-weighted mean pooling (0.6 OCR + 0.4 ASR)
        if clean_ocr or clean_asr:
            try:
                ocr_chunks = _chunk_text(clean_ocr, max_words=40, overlap=10) if clean_ocr else []
                asr_chunks = _chunk_text(clean_asr, max_words=40, overlap=10) if clean_asr else []
                v_ocr = _encode_text_chunks(ocr_chunks)
                v_asr = _encode_text_chunks(asr_chunks)

                if v_ocr is not None and v_asr is not None:
                    # 60% OCR Slide Keywords + 40% Spoken ASR Transcript
                    weighted = 0.6 * v_ocr + 0.4 * v_asr
                    norm = float(np.linalg.norm(weighted))
                    txt_vec = weighted / norm if norm > 0 else weighted
                elif v_ocr is not None:
                    txt_vec = v_ocr
                elif v_asr is not None:
                    txt_vec = v_asr
            except Exception as txt_exc:
                logger.warning("Failed to encode OCR/ASR text with SigLIP 2: %s", txt_exc)
                txt_vec = None

        # Fallback / Single-text path (e.g. search queries or unified input text)
        if txt_vec is None and (clean_text or img_vec is None):
            if not clean_text:
                clean_text = "Slide visual figure / diagram"
            try:
                chunks = _chunk_text(clean_text, max_words=40, overlap=10)
                txt_vec = _encode_text_chunks(chunks)
            except Exception as txt_exc:
                logger.warning("Failed to encode text with SigLIP 2: %s", txt_exc)
                txt_vec = None

        # 3. Multimodal Fusion or Single-Modality Selection
        if img_vec is not None and txt_vec is not None:
            fused = (img_vec + txt_vec) / 2.0
            norm = float(np.linalg.norm(fused))
            final_vec = fused / norm if norm > 0 else fused
            target = "multimodal"
        elif img_vec is not None:
            final_vec = img_vec
            target = "visual"
        elif txt_vec is not None:
            final_vec = txt_vec
            target = "text"
        else:
            extra_kwargs = {}
            if ocr_text is not None:
                extra_kwargs["ocr_text"] = ocr_text
            if asr_text is not None:
                extra_kwargs["asr_text"] = asr_text
            return await self.fallback.process(
                text=text,
                image=image,
                dimension=dimension,
                **extra_kwargs,
            )

        # 4. Dimension adaptation if caller requested specific target dimension
        if len(final_vec) != dimension:
            if len(final_vec) > dimension:
                final_vec = final_vec[:dimension]
            else:
                pad = np.zeros(dimension - len(final_vec), dtype=np.float32)
                final_vec = np.concatenate([final_vec, pad])
            norm = float(np.linalg.norm(final_vec))
            if norm > 0:
                final_vec = final_vec / norm

        return DenseEmbeddingRecord(
            embedding=final_vec.tolist(),
            dimension=dimension,
            target=target,
        )
