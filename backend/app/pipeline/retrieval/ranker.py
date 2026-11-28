"""
Abstract base class and default implementation for Module 9: Multimodal Score Fusion & Candidate Ranker.
"""
import os
from abc import ABC, abstractmethod
from typing import List, Dict, Set, Optional
from app.core.text_tokenizer import content_terms, tokenize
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
        segment_texts_map: Optional[Dict[str, str]] = None,
        segment_ocr_map: Optional[Dict[str, str]] = None,
        on_screen_text_boost: float = 1.25,
        segment_asr_map: Optional[Dict[str, str]] = None,
        segment_formula_map: Optional[Dict[str, str]] = None,
        partial_segment_ids: Optional[Set[str]] = None,
    ) -> List[CandidateRecord]:
        pass


# Stable output order for matched_modalities.
_MODALITY_ORDER = (SearchModality.OCR, SearchModality.ASR, SearchModality.VISUAL)


def lexical_modalities(
    query_terms: Set[str],
    slide_text: Optional[str],
    speech_text: Optional[str],
) -> Set[SearchModality]:
    """Which text sources explain a lexical (BM25) hit.

    OCR when a query content term occurs in the slide text (OCR + recognised formulas),
    ASR when one occurs in the speech transcript; both when both do. Empty when neither
    overlaps (the hit came from e.g. figure-type placeholder text).
    """
    found: Set[SearchModality] = set()
    if query_terms & content_terms(slide_text or ""):
        found.add(SearchModality.OCR)
    if query_terms & content_terms(speech_text or ""):
        found.add(SearchModality.ASR)
    return found


class ReciprocalRankFusionRanker(BaseScoreFusionRanker):
    """
    Multimodal fusion engine.
    Fuses lexical BM25 and dense vector similarities, normalizes confidence [0.0, 1.0],
    applies categorical figure type boost (+20% default), and records contributing modalities.

    Out-of-domain gate (when ``segment_texts_map`` is given): a candidate is kept only if
      * enough of the query's content terms (stopwords removed) occur in its own text
        (coverage >= MIN_TERM_COVERAGE and at least min(MIN_MATCHED_TERMS, #terms) terms), or
      * its dense cosine similarity is >= DENSE_MIN_COSINE, or
      * the query asks for a figure type the segment contains and >= 1 content term matches, or
      * the quoted on-screen text of the query (QuerySchema.on_screen_text) appears in its OCR.
    Quoted on-screen text matches are also boosted (x on_screen_text_boost).
    Without ``segment_texts_map`` the legacy raw-score gate (MIN_ABSOLUTE_SCORE) is used.

    Modality attribution (``matched_modalities``): a lexical hit is tagged OCR and/or ASR
    according to which of the segment's texts (``segment_ocr_map`` + ``segment_formula_map``
    vs ``segment_asr_map``) share a content term with the query; a dense hit or a
    figure-type match is tagged VISUAL. Without the per-source maps every lexical hit is
    tagged OCR (legacy behaviour).

    Partial index (``partial_segment_ids``: segments of videos that are still being indexed,
    so their OCR/ASR text may not be in the index yet): these skip the content-word gate and
    the absolute-score gate, which would otherwise drop nearly every visual-only match, and are
    ranked by their fused score. Their confidence scale is at least PARTIAL_CONFIDENCE_SCALE so
    the best of them can pass min_confidence; the VLM verifier is the quality gate for them.
    Without partial segments the ranking is unchanged.
    """

    MIN_ABSOLUTE_SCORE = 0.30
    MIN_TERM_COVERAGE = 0.5
    MIN_MATCHED_TERMS = 2

    def __init__(self, dense_min_cosine: Optional[float] = None, partial_confidence_scale: Optional[float] = None):
        # Needs recalibration against real SigLIP2 cosine ranges; overridable via env.
        if dense_min_cosine is None:
            dense_min_cosine = float(os.getenv("RANKER_DENSE_MIN_COSINE", "0.60"))
        self.dense_min_cosine = dense_min_cosine
        if partial_confidence_scale is None:
            partial_confidence_scale = float(os.getenv("RANKER_PARTIAL_CONFIDENCE_SCALE", "0.60"))
        self.partial_confidence_scale = partial_confidence_scale

    def _passes_relevance_gate(
        self,
        query_terms: Set[str],
        candidate_text: str,
        dense_cosine: float,
        figure_match: bool,
    ) -> bool:
        if dense_cosine >= self.dense_min_cosine:
            return True
        if not query_terms:
            return False
        matched = len(query_terms & content_terms(candidate_text))
        if figure_match and matched >= 1:
            return True
        coverage = matched / len(query_terms)
        return coverage >= self.MIN_TERM_COVERAGE and matched >= min(self.MIN_MATCHED_TERMS, len(query_terms))

    async def process(
        self,
        lexical_scores: List[ScoredCandidate],
        dense_scores: List[ScoredCandidate],
        query_schema: QuerySchema,
        min_confidence: float = 0.40,
        max_results: int = 5,
        figure_type_boost: float = 1.20,
        segment_figures_map: Optional[Dict[str, List[str]]] = None,
        segment_texts_map: Optional[Dict[str, str]] = None,
        segment_ocr_map: Optional[Dict[str, str]] = None,
        on_screen_text_boost: float = 1.25,
        segment_asr_map: Optional[Dict[str, str]] = None,
        segment_formula_map: Optional[Dict[str, str]] = None,
        partial_segment_ids: Optional[Set[str]] = None,
    ) -> List[CandidateRecord]:
        partial = partial_segment_ids or set()
        aggregated_scores: Dict[str, float] = {}
        modalities_map: Dict[str, Set[SearchModality]] = {}
        best_dense: Dict[str, float] = {}

        # Topic is the prompt minus parsed constraints (e.g. "in the second half").
        query_terms = content_terms(query_schema.topic or query_schema.raw_prompt or "")
        attribute_sources = segment_ocr_map is not None or segment_asr_map is not None

        for item in lexical_scores:
            seg_id = item.segment_id
            aggregated_scores[seg_id] = aggregated_scores.get(seg_id, 0.0) + float(item.score)
            mods = modalities_map.setdefault(seg_id, set())
            if attribute_sources:
                slide_text = " ".join(
                    t for t in ((segment_ocr_map or {}).get(seg_id, ""), (segment_formula_map or {}).get(seg_id, "")) if t
                )
                mods |= lexical_modalities(query_terms, slide_text, (segment_asr_map or {}).get(seg_id, ""))
            else:
                mods.add(SearchModality.OCR)

        for item in dense_scores:
            norm_sim = max(0.0, float(item.score))
            best_dense[item.segment_id] = max(best_dense.get(item.segment_id, 0.0), norm_sim)
            aggregated_scores[item.segment_id] = aggregated_scores.get(item.segment_id, 0.0) + (norm_sim * 2.0)
            modalities_map.setdefault(item.segment_id, set()).add(SearchModality.VISUAL)

        if not aggregated_scores:
            return []

        # Apply figure type boost if query explicitly requests a figure type and candidate segment contains matching figures
        figure_matches: Set[str] = set()
        if query_schema.figure_type and segment_figures_map:
            target_fig = (
                query_schema.figure_type.value
                if hasattr(query_schema.figure_type, "value")
                else str(query_schema.figure_type).lower()
            )
            for seg_id, score in list(aggregated_scores.items()):
                seg_figs = [f.lower() for f in segment_figures_map.get(seg_id, [])]
                if target_fig in seg_figs:
                    figure_matches.add(seg_id)
                    aggregated_scores[seg_id] = score * figure_type_boost
                    modalities_map.setdefault(seg_id, set()).add(SearchModality.VISUAL)

        # Boost segments whose OCR contains the quoted on-screen text (normalized phrase match).
        on_screen_matches: Set[str] = set()
        quote_tokens = tokenize(query_schema.on_screen_text or "")
        if quote_tokens and segment_ocr_map:
            phrase = f" {' '.join(quote_tokens)} "
            for seg_id, score in list(aggregated_scores.items()):
                if phrase in f" {' '.join(tokenize(segment_ocr_map.get(seg_id, '')))} ":
                    on_screen_matches.add(seg_id)
                    aggregated_scores[seg_id] = score * on_screen_text_boost
                    modalities_map.setdefault(seg_id, set()).add(SearchModality.OCR)

        if segment_texts_map is not None:
            # Content-word relevance gate (see class docstring).
            aggregated_scores = {
                seg_id: score
                for seg_id, score in aggregated_scores.items()
                if seg_id in on_screen_matches
                or seg_id in partial
                or self._passes_relevance_gate(
                    query_terms,
                    segment_texts_map.get(seg_id, ""),
                    best_dense.get(seg_id, 0.0),
                    seg_id in figure_matches,
                )
            }
            if not aggregated_scores:
                return []

        max_score = max(aggregated_scores.values()) if aggregated_scores else 1.0

        if partial:
            # The absolute gate applies to fully indexed segments only.
            full_max = max((v for k, v in aggregated_scores.items() if k not in partial), default=None)
            if full_max is not None and full_max < self.MIN_ABSOLUTE_SCORE:
                aggregated_scores = {k: v for k, v in aggregated_scores.items() if k in partial}
                if not aggregated_scores:
                    return []
                max_score = max(aggregated_scores.values())
        # Legacy absolute gate: a trivially low best raw score means no genuine matches.
        elif max_score < self.MIN_ABSOLUTE_SCORE:
            return []

        sorted_ids = sorted(aggregated_scores.keys(), key=lambda s: aggregated_scores[s], reverse=True)

        candidates: List[CandidateRecord] = []
        for seg_id in sorted_ids[:max_results]:
            raw_score = aggregated_scores[seg_id]
            ratio = raw_score / max_score if max_score > 0 else 0.0
            conf_scale = min(1.0, max_score / 1.0)
            if seg_id in partial:
                conf_scale = max(conf_scale, self.partial_confidence_scale)
            conf = min(0.99, max(0.0, ratio * conf_scale))
            if conf >= min_confidence:
                candidates.append(
                    CandidateRecord(
                        segment_id=seg_id,
                        confidence=round(conf, 4),
                        matched_modalities=[
                            m for m in _MODALITY_ORDER if m in (modalities_map.get(seg_id) or {SearchModality.OCR})
                        ],
                    )
                )

        return candidates

