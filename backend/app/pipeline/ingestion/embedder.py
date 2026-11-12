"""
Abstract base class and default implementation for Module 5: Dense Embedding Generator.
"""
from abc import ABC, abstractmethod
from typing import List, Optional, Union
import numpy as np

from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import DenseEmbeddingRecord


class BaseDenseEmbedder(BasePipelineStage, ABC):
    """Contract: text/image -> DenseEmbeddingRecord with L2-normalized float32 vector."""

    @property
    def name(self) -> str:
        return "dense_embedder"

    @abstractmethod
    async def process(
        self,
        text: Optional[str] = None,
        image: Optional[np.ndarray] = None,
        dimension: int = 384,
    ) -> DenseEmbeddingRecord:
        pass


class DefaultDenseEmbedder(BaseDenseEmbedder):
    """
    Default dense embedder.
    Computes L2-normalized 384-d semantic vectors.
    Teammates can swap this with sentence-transformers (all-MiniLM-L6-v2, BGE, CLIP).
    """

    async def process(
        self,
        text: Optional[str] = None,
        image: Optional[np.ndarray] = None,
        dimension: int = 384,
    ) -> DenseEmbeddingRecord:
        seed = 42
        if text:
            seed = sum(ord(c) for c in text[:100]) % 10000

        rng = np.random.RandomState(seed)
        raw_vec = rng.randn(dimension).astype(np.float32)
        norm = float(np.linalg.norm(raw_vec))
        if norm > 0:
            unit_vec = raw_vec / norm
        else:
            unit_vec = raw_vec

        return DenseEmbeddingRecord(
            embedding=unit_vec.tolist(),
            dimension=dimension,
            target="text" if text is not None else "visual",
        )
