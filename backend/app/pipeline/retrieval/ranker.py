"""
Abstract base class and default implementation for Module 9: Multimodal Score Fusion & Candidate Ranker.
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Set, Optional
from app.pipeline.base import BasePipelineStage
from app.schemas.pipeline import ScoredCandidate, CandidateRecord, QuerySchema, SearchModality


class BaseScoreFusionRanker(BasePipelineStage, ABC):
    """Contract: lexical_scores, dense_scores, query_schema -> List[CandidateRecord]."""

    @property
    def name(self) -> str:
        return "score_fusion_ranker"

    @abstractmethod
    async def process(
        self,
        lexical_scores: List[ScoredCandidate],
        dense_scores: List[ScoredCandidate],
        query_schema: QuerySchema,
        min_confidence: float = 0.40,
        max_results: int = 5,
        figure_type_boost: float = 1.20,
        segment_figures_map: Optional[Dict[str, List[str]]] = None,
    ) -> List[CandidateRecord]:
        pass


class ReciprocalRankFusionRanker(BaseScoreFusionRanker):
    """
    Multimodal fusion engine.
    Fuses lexical BM25 and dense vector similarities, normalizes confidence [0.0, 1.0],
    applies categorical figure type boost (+20% default), and records contributing modalities.
    """

    async def process(
        self,
        lexical_scores: List[ScoredCandidate],
        dense_scores: List[ScoredCandidate],
        query_schema: QuerySchema,
        min_confidence: float = 0.40,
        max_results: int = 5,
        figure_type_boost: float = 1.20,
        segment_figures_map: Optional[Dict[str, List[str]]] = None,
    ) -> List[CandidateRecord]:
        aggregated_scores: Dict[str, float] = {}
        modalities_map: Dict[str, Set[SearchModality]] = {}

        for item in lexical_scores:
            aggregated_scores[item.segment_id] = aggregated_scores.get(item.segment_id, 0.0) + float(item.score)
            modalities_map.setdefault(item.segment_id, set()).add(SearchModality.OCR)

        for item in dense_scores:
            norm_sim = max(0.0, float(item.score))
            aggregated_scores[item.segment_id] = aggregated_scores.get(item.segment_id, 0.0) + (norm_sim * 2.0)
            modalities_map.setdefault(item.segment_id, set()).add(SearchModality.VISUAL)

        if not aggregated_scores:
            return []

        # Apply figure type boost if query explicitly requests a figure type and candidate segment contains matching figures
        if query_schema.figure_type and segment_figures_map:
            target_fig = (
                query_schema.figure_type.value
                if hasattr(query_schema.figure_type, "value")
                else str(query_schema.figure_type).lower()
            )
            for seg_id, score in list(aggregated_scores.items()):
                seg_figs = [f.lower() for f in segment_figures_map.get(seg_id, [])]
                if target_fig in seg_figs:
                    aggregated_scores[seg_id] = score * figure_type_boost
                    modalities_map.setdefault(seg_id, set()).add(SearchModality.VISUAL)

        max_score = max(aggregated_scores.values()) if aggregated_scores else 1.0

        # Absolute relevance gate: if the best candidate has a trivially low raw score,
        # the query has no genuine matches in this index — return empty.
        MIN_ABSOLUTE_SCORE = 0.30
        if max_score < MIN_ABSOLUTE_SCORE:
            return []

        sorted_ids = sorted(aggregated_scores.keys(), key=lambda s: aggregated_scores[s], reverse=True)

        candidates: List[CandidateRecord] = []
        for seg_id in sorted_ids[:max_results]:
            raw_score = aggregated_scores[seg_id]
            ratio = raw_score / max_score if max_score > 0 else 0.0
            conf_scale = min(1.0, max_score / 1.0)
            conf = min(0.99, max(0.0, ratio * conf_scale))
            if conf >= min_confidence:
                candidates.append(
                    CandidateRecord(
                        segment_id=seg_id,
                        confidence=round(conf, 4),
                        matched_modalities=list(modalities_map.get(seg_id, {SearchModality.OCR})),
                    )
                )

        return candidates

