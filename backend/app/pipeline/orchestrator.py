"""
Pipeline Orchestrator for the CS252 Lecture Navigation System.
Coordinates the offline ingestion pipeline and the online retrieval pipeline.
Conforms to ADR: pipeline-model-io-specification.md.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import List, Optional, Callable, Dict, Any
import numpy as np
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, KEYFRAMES_DIR
from app.core.search_index import SearchIndexManager
from app.models.db_models import VideoModel, SegmentModel, JobModel, CorpusModel, generate_id
from app.schemas.search import (
    SearchRequest,
    SearchResponse,
    SearchHit,
    SearchModality,
)
from app.services.metadata_service import MetadataService

# Ingestion stages
from app.pipeline.ingestion.segmenter import BaseVisualSegmenter, DefaultVisualSegmenter
from app.pipeline.ingestion.asr import BaseASREngine, DefaultASREngine
from app.pipeline.ingestion.ocr import BaseOCREngine, DefaultOCREngine
from app.pipeline.ingestion.figures import BaseFigureDetector, DefaultFigureDetector
from app.pipeline.ingestion.embedder import BaseDenseEmbedder, DefaultDenseEmbedder

# Retrieval stages
from app.pipeline.retrieval.intent_parser import BaseIntentParser, DefaultIntentParser
from app.pipeline.retrieval.retrievers import LexicalSearchEngine, DenseVectorSearchEngine
from app.pipeline.retrieval.ranker import BaseScoreFusionRanker, ReciprocalRankFusionRanker
from app.pipeline.retrieval.verifier import BaseVLMVerifier, DefaultVLMVerifier


def get_default_segmenter_stage() -> BaseVisualSegmenter:
    """Instantiate Segmenter based on USE_REAL_SEGMENTER env flag."""
    if os.getenv("USE_REAL_SEGMENTER", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.segmenter import PySceneDetectVisualSegmenter
        return PySceneDetectVisualSegmenter()
    return DefaultVisualSegmenter()


def get_default_asr_stage() -> BaseASREngine:
    """Instantiate ASR stage based on USE_REAL_ASR env flag."""
    if os.getenv("USE_REAL_ASR", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.asr import FasterWhisperASREngine
        return FasterWhisperASREngine()
    return DefaultASREngine()


def get_default_ocr_stage() -> BaseOCREngine:
    """Instantiate OCR stage based on USE_REAL_OCR env flag."""
    if os.getenv("USE_REAL_OCR", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.ocr import PPStructureV3OCREngine
        return PPStructureV3OCREngine()
    return DefaultOCREngine()


def get_default_figures_stage() -> BaseFigureDetector:
    """Instantiate Figure detector stage based on USE_REAL_OCR env flag."""
    if os.getenv("USE_REAL_OCR", "0").lower() in ("1", "true", "yes"):
        from app.pipeline.ingestion.figures import PPStructureV3FigureDetector
        return PPStructureV3FigureDetector()
    return DefaultFigureDetector()


class PipelineOrchestrator:
    """
    Central orchestrator coordinating offline video ingestion and online query retrieval.
    Teammates can plug in their own custom stage implementations by injecting them
    at initialization.
    """

    def __init__(
        self,
        # Ingestion stages
        segmenter: Optional[BaseVisualSegmenter] = None,
        asr: Optional[BaseASREngine] = None,
        ocr: Optional[BaseOCREngine] = None,
        figures: Optional[BaseFigureDetector] = None,
        embedder: Optional[BaseDenseEmbedder] = None,
        # Retrieval stages
        intent_parser: Optional[BaseIntentParser] = None,
        lexical_search: Optional[LexicalSearchEngine] = None,
        dense_search: Optional[DenseVectorSearchEngine] = None,
        ranker: Optional[BaseScoreFusionRanker] = None,
        verifier: Optional[BaseVLMVerifier] = None,
    ):
        # Initialize pluggable ingestion stages
        self.segmenter = segmenter or get_default_segmenter_stage()
        self.asr = asr or get_default_asr_stage()
        self.ocr = ocr or get_default_ocr_stage()
        self.figures = figures or get_default_figures_stage()
        self.embedder = embedder or DefaultDenseEmbedder()

        # Initialize pluggable retrieval stages
        self.intent_parser = intent_parser or DefaultIntentParser()
        self.lexical_search = lexical_search or LexicalSearchEngine()
        self.dense_search = dense_search or DenseVectorSearchEngine()
        self.ranker = ranker or ReciprocalRankFusionRanker()
        self.verifier = verifier or DefaultVLMVerifier()

    # -----------------------------------------------------------------------
    # Part 1: Offline Ingestion Pipeline Execution
    # -----------------------------------------------------------------------

    async def run_ingestion_pipeline(
        self,
        video_id: str,
        job_id: str,
        mode: str = "basic",
        db_factory: Callable[[], Session] = SessionLocal,
    ) -> None:
        """
        Executes the end-to-end offline ingestion pipeline:
        1. Segmenting: Purely visual transition detection & keyframe extraction.
        2. Transcribing: Concurrently run speech recognition (ASR).
        3. OCR: Extract text and LaTeX equations on keyframe images.
        4. Figure Detection: Classify charts, diagrams, tables, and de-render.
        5. Embedding & Indexing: Dense text/image embeddings, FAISS and BM25 index build.
        6. Metadata Sync: Canonical metadata.json export and DB record update.
        """
        db = db_factory()
        job: Optional[JobModel] = None
        try:
            job = db.query(JobModel).filter(JobModel.id == job_id).first()
            video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
            if not job or not video:
                return

            video_path = Path(video.file_path)
            keyframe_dir = KEYFRAMES_DIR / video_id

            # Stage 1: Visual Slide Segmentation
            job.status = "segmenting"
            job.progress_percent = 20
            job.detail_message = "Detecting visual scene boundaries and extracting slide keyframes..."
            db.commit()

            segments_task = asyncio.create_task(
                self.segmenter.process(
                    video_path=video_path,
                    keyframe_dir=keyframe_dir,
                    video_id=video_id,
                )
            )

            # Stage 2: Audio Transcription (runs concurrently with video segmentation)
            job.status = "transcribing"
            job.progress_percent = 40
            job.detail_message = "Running speech-to-text recognition (ASR)..."
            db.commit()

            asr_task = asyncio.create_task(
                self.asr.process(audio_input=video_path)
            )

            # Await both parallel stages
            segments, asr_result = await asyncio.gather(segments_task, asr_task)

            # Clear any existing segments for idempotency
            db.query(SegmentModel).filter(SegmentModel.video_id == video_id).delete()

            # Stage 3: OCR on Keyframes
            job.status = "ocr"
            job.progress_percent = 60
            job.detail_message = "Running optical character recognition and formula parsing..."
            db.commit()

            ocr_results = []
            for seg in segments:
                ocr_res = await self.ocr.process(
                    keyframe_image=seg.keyframe_path,
                    slide_index=seg.index,
                )
                ocr_results.append(ocr_res)

            # Stage 4: Figure and Chart Detection
            job.status = "figure_detection"
            job.progress_percent = 80
            job.detail_message = "Detecting charts, diagrams, tables, and visual figures..."
            db.commit()

            figure_results = []
            for seg in segments:
                figs = await self.figures.process(
                    keyframe_image=seg.keyframe_path,
                    slide_index=seg.index,
                )
                figure_results.append(figs)

            # Stage 5: Dense Embedding and Indexing
            job.status = "indexing"
            job.progress_percent = 95
            job.detail_message = "Computing dense embeddings and updating search indices..."
            db.commit()

            created_segments: List[SegmentModel] = []
            seg_ids: List[str] = []
            seg_texts: List[str] = []
            embeddings_list: List[List[float]] = []

            for idx, seg in enumerate(segments):
                seg_id = generate_id("seg")
                ocr_item = ocr_results[idx]
                figs_item = figure_results[idx]

                # Map words within segment time window
                seg_words = [
                    w.model_dump()
                    for w in asr_result.words
                    if seg.start_time <= w.start <= seg.end_time
                ]
                seg_asr_text = " ".join(w["word"] for w in seg_words)
                if not seg_asr_text and asr_result.full_transcript:
                    seg_asr_text = asr_result.full_transcript[:120]

                # Convert models to JSON
                ocr_blocks_json = json.dumps([b.model_dump() for b in ocr_item.blocks])
                figures_json = json.dumps([f.model_dump() for f in figs_item])
                has_figures = len(figs_item) > 0

                db_seg = SegmentModel(
                    id=seg_id,
                    video_id=video_id,
                    segment_index=seg.index,
                    start_time=seg.start_time,
                    end_time=seg.end_time,
                    keyframe_hash=seg.keyframe_hash,
                    keyframe_path=seg.keyframe_path,
                    ocr_text=ocr_item.full_text,
                    ocr_json=ocr_blocks_json,
                    asr_transcript=seg_asr_text,
                    asr_words_json=json.dumps(seg_words),
                    has_figures=has_figures,
                    figures_json=figures_json,
                )
                db.add(db_seg)
                created_segments.append(db_seg)
                seg_ids.append(seg_id)

                combined_text = f"{ocr_item.full_text} {seg_asr_text}"
                seg_texts.append(combined_text)

                # Compute dense embedding
                emb_record = await self.embedder.process(text=combined_text, dimension=384)
                embeddings_list.append(emb_record.embedding)

            # Add to FAISS and BM25 search indices
            embeddings_matrix = np.array(embeddings_list, dtype=np.float32)
            index_mgr = SearchIndexManager(index_name=video_id, embedding_dim=384)
            index_mgr.add_segments(segment_ids=seg_ids, texts=seg_texts, embeddings=embeddings_matrix)

            # Update video metadata
            if not video.duration or video.duration == 0.0:
                video.duration = max((s.end_time for s in segments), default=len(created_segments) * 180.0)
            video.slide_count = len(created_segments)
            video.status = "ready"
            video.updated_at = datetime.now(timezone.utc)

            job.status = "completed"
            job.progress_percent = 100
            job.detail_message = "Video preprocessing and indexing completed successfully."
            job.finished_at = datetime.now(timezone.utc)
            db.commit()

            # Automatically export canonical metadata.json
            try:
                MetadataService.export_canonical_metadata(db=db, video_id=video.id)
            except Exception:
                pass

        except Exception as exc:
            db.rollback()
            if job:
                job.status = "failed"
                job.error = str(exc)
                db.commit()
            raise
        finally:
            db.close()

    # -----------------------------------------------------------------------
    # Part 2: Online Retrieval Pipeline Execution
    # -----------------------------------------------------------------------

    async def execute_search(self, db: Session, req: SearchRequest) -> SearchResponse:
        """
        Executes the online retrieval pipeline:
        1. Prompt Intent Parsing (natural language to structured schema).
        2. Lexical and Dense Vector Candidate Retrieval across target videos.
        3. Multimodal Score Fusion and Ranker.
        4. VLM Visual Verifier for top candidates.
        """
        # Step 1: Parse natural language prompt
        query_schema = await self.intent_parser.process(raw_prompt=req.query)

        # Collect target video IDs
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
                parsed_schema=query_schema,
                results_count=0,
                hits=[],
            )

        # Step 2: Retrieve candidates via Lexical & Vector search engines
        all_lexical_hits = []
        all_dense_hits = []

        # Dense query vector
        query_seed = sum(ord(c) for c in req.query) % 10000
        rng = np.random.RandomState(query_seed)
        query_vec = rng.randn(384).astype(np.float32)
        norm = float(np.linalg.norm(query_vec))
        if norm > 0:
            query_vec = query_vec / norm

        for vid in video_ids:
            lexical_hits = await self.lexical_search.process(
                query=req.query,
                video_id=vid,
                top_k=req.max_results,
            )
            dense_hits = await self.dense_search.process(
                query_vector=query_vec,
                video_id=vid,
                top_k=req.max_results,
            )
            all_lexical_hits.extend(lexical_hits)
            all_dense_hits.extend(dense_hits)

        # Step 3: Multimodal score fusion and ranking
        candidates = await self.ranker.process(
            lexical_scores=all_lexical_hits,
            dense_scores=all_dense_hits,
            query_schema=query_schema,
            min_confidence=req.min_confidence,
            max_results=req.max_results,
        )

        if not candidates:
            return SearchResponse(
                query=req.query,
                parsed_schema=query_schema,
                results_count=0,
                hits=[],
            )

        # Step 4: VLM Visual Verification & Hit Construction
        hits: List[SearchHit] = []
        for rank, cand in enumerate(candidates, start=1):
            seg = db.query(SegmentModel).filter(SegmentModel.id == cand.segment_id).first()
            if not seg:
                continue

            reason = f"Matched via {', '.join(m.value.upper() for m in cand.matched_modalities)} search."
            final_conf = cand.confidence

            if req.enable_vlm_verification and self.verifier is not None:
                vlm_res = await self.verifier.process(
                    keyframe_image=seg.keyframe_path or "",
                    raw_prompt=req.query,
                    ocr_context=seg.ocr_text or "",
                    asr_context=seg.asr_transcript or "",
                )
                if vlm_res.is_verified:
                    reason = vlm_res.reason
                    final_conf = round((cand.confidence + vlm_res.adjusted_confidence) / 2.0, 4)

            # Slide and speech snippets
            slide_snippet = seg.ocr_text[:120] if seg.ocr_text else None
            speech_snippet = seg.asr_transcript[:120] if seg.asr_transcript else None

            keyframe_url = f"/api/v1/media/keyframes/{seg.video_id}/{seg.id}.jpg"
            video_rec = seg.video

            hits.append(
                SearchHit(
                    hit_rank=rank,
                    video_id=seg.video_id,
                    video_title=video_rec.title if video_rec else "Untitled Video",
                    segment_id=seg.id,
                    timestamp=seg.start_time,
                    end_timestamp=seg.end_time,
                    confidence=final_conf,
                    reason=reason,
                    matched_modalities=cand.matched_modalities,
                    keyframe_thumbnail_url=keyframe_url,
                    slide_snippet=slide_snippet,
                    speech_snippet=speech_snippet,
                )
            )

        return SearchResponse(
            query=req.query,
            parsed_schema=query_schema,
            results_count=len(hits),
            hits=hits,
        )


# Global default instance of the orchestrator
default_orchestrator = PipelineOrchestrator()
