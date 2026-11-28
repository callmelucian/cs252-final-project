"""
End-to-end integration test for both Offline Ingestion and Online Retrieval pipelines.
"""
from datetime import datetime, timezone
from pathlib import Path
import pytest
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, UPLOADS_DIR, KEYFRAMES_DIR
from app.models.db_models import VideoModel, JobModel, SegmentModel, generate_id
from app.pipeline.orchestrator import PipelineOrchestrator
from app.schemas.search import SearchRequest, SearchTarget


@pytest.mark.anyio
async def test_end_to_end_ingestion_and_search_pipeline(tmp_path):
    db: Session = SessionLocal()
    video_id = generate_id("vid")
    job_id = generate_id("job")

    # Create dummy video file on disk
    dummy_video_file = UPLOADS_DIR / f"{video_id}.mp4"
    dummy_video_file.parent.mkdir(parents=True, exist_ok=True)
    dummy_video_file.write_bytes(b"dummy mp4 video bytes for testing")

    try:
        # Create Video and Job records
        video = VideoModel(
            id=video_id,
            title="Introduction to Residual Networks",
            filename=f"{video_id}.mp4",
            file_path=str(dummy_video_file),
            status="processing",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        job = JobModel(
            id=job_id,
            video_id=video_id,
            status="queued",
            progress_percent=0,
            detail_message="Starting v1 pipeline...",
            started_at=datetime.now(timezone.utc),
        )
        db.add(video)
        db.add(job)
        db.commit()

        # Execute Ingestion Pipeline
        orch = PipelineOrchestrator()
        await orch.run_ingestion_pipeline(video_id=video_id, job_id=job_id)

        # 1. Verify Ingestion outputs
        db.refresh(job)
        db.refresh(video)
        assert job.status == "completed"
        assert job.progress_percent == 100
        assert video.status == "ready"
        assert video.slide_count is not None
        assert video.slide_count >= 1

        segments = db.query(SegmentModel).filter(SegmentModel.video_id == video_id).all()
        assert len(segments) == video.slide_count
        for seg in segments:
            assert seg.start_time is not None
            assert seg.end_time is not None
            assert seg.end_time >= seg.start_time
            assert seg.keyframe_path is not None

        # 2. Execute Online Search Pipeline
        search_req = SearchRequest(
            query="ResNet deep residual architecture",
            target=SearchTarget(type="video", id=video_id),
            max_results=5,
            min_confidence=0.40,
            enable_vlm_verification=True,
        )
        search_res = await orch.execute_search(db=db, req=search_req)

        assert search_res.query == "ResNet deep residual architecture"
        assert search_res.results_count >= 1
        assert len(search_res.hits) >= 1
        top_hit = search_res.hits[0]
        assert top_hit.video_id == video_id
        assert top_hit.hit_rank == 1
        assert top_hit.confidence >= 0.40
        assert top_hit.reason is not None

    finally:
        # Cleanup DB and created video file
        try:
            db.query(SegmentModel).filter(SegmentModel.video_id == video_id).delete()
            db.query(JobModel).filter(JobModel.video_id == video_id).delete()
            db.query(VideoModel).filter(VideoModel.id == video_id).delete()
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()

        if dummy_video_file.exists():
            dummy_video_file.unlink(missing_ok=True)


@pytest.mark.anyio
async def test_empty_slide_fallback_embedding(monkeypatch):
    """
    Verifies that when a slide has zero OCR text and zero speech transcript,
    the orchestrator constructs fallback descriptive text (e.g. 'Slide 1: table, chart')
    so that embedding generation proceeds without generating zero-token embeddings.
    """
    from unittest.mock import AsyncMock
    from app.schemas.pipeline import (
        SegmentRecord,
        ASRResultRecord,
        OCRResultRecord,
        FigureRecord,
        FigureType,
    )

    db: Session = SessionLocal()
    video_id = generate_id("vid")
    job_id = generate_id("job")

    dummy_video_file = UPLOADS_DIR / f"{video_id}.mp4"
    dummy_video_file.parent.mkdir(parents=True, exist_ok=True)
    dummy_video_file.write_bytes(b"dummy")

    try:
        video = VideoModel(
            id=video_id,
            title="Pure Visual Lecture",
            filename=f"{video_id}.mp4",
            file_path=str(dummy_video_file),
            status="processing",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        job = JobModel(
            id=job_id,
            video_id=video_id,
            status="queued",
            progress_percent=0,
            detail_message="Starting...",
            started_at=datetime.now(timezone.utc),
        )
        db.add(video)
        db.add(job)
        db.commit()

        # Mock segmenter, ASR (empty), OCR (empty), figures (diagram detected)
        mock_seg = AsyncMock()
        mock_seg.process.return_value = [
            SegmentRecord(
                index=1,
                start_time=0.0,
                end_time=15.0,
                keyframe_path="kf1.png",
                keyframe_hash="hash1",
            )
        ]
        mock_asr = AsyncMock()
        mock_asr.process.return_value = ASRResultRecord(full_transcript="", words=[])

        mock_ocr = AsyncMock()
        mock_ocr.process.return_value = OCRResultRecord(full_text="", blocks=[])

        mock_fig = AsyncMock()
        mock_fig.process.return_value = [
            FigureRecord(
                type=FigureType.DIAGRAM,
                bbox=[0.1, 0.1, 0.9, 0.9],
                confidence=0.95,
            )
        ]

        mock_embedder = AsyncMock()
        mock_embedder.dimension = 768
        from app.schemas.pipeline import DenseEmbeddingRecord
        mock_embedder.process.return_value = DenseEmbeddingRecord(
            embedding=[0.0] * 768,
            dimension=768,
            target="text",
        )

        orch = PipelineOrchestrator(
            segmenter=mock_seg,
            asr=mock_asr,
            ocr=mock_ocr,
            figures=mock_fig,
            embedder=mock_embedder,
        )

        await orch.run_ingestion_pipeline(video_id=video_id, job_id=job_id)

        # Check the slide text was embedded once, as fallback text containing the figure name
        # (progressive indexing embeds the keyframe image separately, with no text).
        text_calls = [c for c in mock_embedder.process.call_args_list if c.kwargs.get("text")]
        assert len(text_calls) == 1
        passed_text = text_calls[0].kwargs.get("text")
        assert "Slide 1: diagram" in passed_text

    finally:
        try:
            db.query(SegmentModel).filter(SegmentModel.video_id == video_id).delete()
            db.query(JobModel).filter(JobModel.video_id == video_id).delete()
            db.query(VideoModel).filter(VideoModel.id == video_id).delete()
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()

        if dummy_video_file.exists():
            dummy_video_file.unlink(missing_ok=True)
