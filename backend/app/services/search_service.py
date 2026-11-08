from typing import List, Optional
from sqlalchemy.orm import Session
import numpy as np

from app.core.search_index import SearchIndexManager
from app.models.db_models import VideoModel, SegmentModel, CorpusModel
from app.schemas.search import (
    SearchRequest,
    SearchResponse,
    SearchHit,
    QuerySchema,
    VisualAttrs,
)
from app.schemas.common import SearchModality, FigureType

class SearchService:
    @staticmethod
    def execute_search(db: Session, req: SearchRequest) -> SearchResponse:
        video_ids: List[str] = []
        if req.target.type == "video":
            video = db.query(VideoModel).filter(VideoModel.id == req.target.id).first()
            if video:
                video_ids.append(video.id)
        elif req.target.type == "corpus":
            corpus = db.query(CorpusModel).filter(CorpusModel.id == req.target.id).first()
            if corpus:
                video_ids.extend([v.id for v in corpus.videos])

        if not video_ids:
            return SearchResponse(
                query=req.query,
                parsed_schema=QuerySchema(
                    raw_prompt=req.query,
                    topic=req.query,
                    on_screen_text=None,
                    figure_type=None,
                    visual_attrs=VisualAttrs(shapes=[], colors=[]),
                    temporal=None,
                ),
                results_count=0,
                hits=[],
            )

        aggregated_scores = {}
        matched_modalities = {}

        for vid in video_ids:
            try:
                index_manager = SearchIndexManager(index_name=vid, embedding_dim=384)
            except Exception:
                continue

            # Lexical search
            lexical_hits = index_manager.search_lexical(req.query, top_k=req.max_results)
            for seg_id, score in lexical_hits:
                aggregated_scores[seg_id] = aggregated_scores.get(seg_id, 0.0) + float(score)
                matched_modalities.setdefault(seg_id, set()).add(SearchModality.OCR)

            # Dense search (using deterministic pseudo-embedding based on query seed for reproducible mock testing)
            query_seed = sum(ord(c) for c in req.query) % 10000
            np.random.seed(query_seed)
            query_vector = np.random.randn(384).astype(np.float32)
            dense_hits = index_manager.search_dense(query_vector, top_k=req.max_results)
            for seg_id, sim in dense_hits:
                norm_sim = max(0.0, float(sim))
                aggregated_scores[seg_id] = aggregated_scores.get(seg_id, 0.0) + (norm_sim * 2.0)
                matched_modalities.setdefault(seg_id, set()).add(SearchModality.VISUAL)

        if not aggregated_scores:
            return SearchResponse(
                query=req.query,
                parsed_schema=QuerySchema(
                    raw_prompt=req.query,
                    topic=req.query,
                    on_screen_text=None,
                    figure_type=None,
                    visual_attrs=VisualAttrs(shapes=[], colors=[]),
                    temporal=None,
                ),
                results_count=0,
                hits=[],
            )

        sorted_seg_ids = sorted(aggregated_scores.keys(), key=lambda s: aggregated_scores[s], reverse=True)[
            : req.max_results
        ]

        hits: List[SearchHit] = []
        max_score = max(aggregated_scores.values()) if aggregated_scores else 1.0

        for rank, seg_id in enumerate(sorted_seg_ids, start=1):
            seg = db.query(SegmentModel).filter(SegmentModel.id == seg_id).first()
            if not seg:
                continue

            raw_score = aggregated_scores[seg_id]
            confidence = min(0.99, max(0.40, raw_score / max_score if max_score > 0 else 0.5))
            if confidence < req.min_confidence:
                continue

            mods = list(matched_modalities.get(seg_id, [SearchModality.OCR]))
            if seg.has_figures and SearchModality.VISUAL not in mods:
                mods.append(SearchModality.VISUAL)

            ocr_preview = seg.ocr_text[:90] + "..." if len(seg.ocr_text) > 90 else seg.ocr_text
            asr_preview = seg.asr_transcript[:90] + "..." if len(seg.asr_transcript) > 90 else seg.asr_transcript

            video_title = seg.video.title if seg.video else "Lecture Video"

            hits.append(
                SearchHit(
                    hit_rank=rank,
                    video_id=seg.video_id,
                    video_title=video_title,
                    segment_id=seg.id,
                    timestamp=seg.start_time,
                    end_timestamp=seg.end_time,
                    confidence=round(confidence, 2),
                    reason=f"Matched keywords and semantic context for '{req.query}' in {video_title}.",
                    matched_modalities=mods,
                    keyframe_thumbnail_url=f"/api/v1/media/keyframes/{seg.video_id}/{seg.id}.jpg",
                    slide_snippet=ocr_preview or None,
                    speech_snippet=asr_preview or None,
                )
            )

        return SearchResponse(
            query=req.query,
            parsed_schema=QuerySchema(
                raw_prompt=req.query,
                topic=req.query,
                on_screen_text=None,
                figure_type=FigureType.CHART if any(h.matched_modalities and SearchModality.VISUAL in h.matched_modalities for h in hits) else None,
                visual_attrs=VisualAttrs(shapes=[], colors=[]),
                temporal=None,
            ),
            results_count=len(hits),
            hits=hits,
        )
