"""
Abstract base class and default implementation for Module 7 & 8: Search Engines (Lexical & Vector).
"""
from abc import ABC, abstractmethod
from typing import List, Tuple
import numpy as np

from app.pipeline.base import BasePipelineStage
from app.core.search_index import SearchIndexManager
from app.schemas.pipeline import ScoredCandidate


class BaseSearchEngine(BasePipelineStage, ABC):
    """Contract: index search operations."""
    pass


class LexicalSearchEngine(BaseSearchEngine):
    """
    Module 7: BM25/Lexical keyword matching.
    Contract: query_string, video_id, top_k -> List[ScoredCandidate].
    """

    @property
    def name(self) -> str:
        return "lexical_search_engine"

    async def process(
        self,
        query: str,
        video_id: str,
        top_k: int = 10,
    ) -> List[ScoredCandidate]:
        try:
            index_mgr = SearchIndexManager(index_name=video_id, embedding_dim=384)
            hits = index_mgr.search_lexical(query, top_k=top_k)
            return [ScoredCandidate(segment_id=seg_id, score=float(score)) for seg_id, score in hits]
        except Exception:
            return []


class DenseVectorSearchEngine(BaseSearchEngine):
    """
    Module 8: Dense vector cosine similarity search.
    Contract: query_vector, video_id, top_k -> List[ScoredCandidate].
    """

    @property
    def name(self) -> str:
        return "dense_vector_search_engine"

    async def process(
        self,
        query_vector: np.ndarray,
        video_id: str,
        top_k: int = 10,
    ) -> List[ScoredCandidate]:
        try:
            index_mgr = SearchIndexManager(index_name=video_id, embedding_dim=384)
            hits = index_mgr.search_dense(query_vector, top_k=top_k)
            return [ScoredCandidate(segment_id=seg_id, score=float(score)) for seg_id, score in hits]
        except Exception:
            return []
