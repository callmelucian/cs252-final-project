"""
Item 2: deleting a video while it is being ingested ends the job cleanly
(cancelled / "video deleted") instead of crashing with FileNotFoundError on
keyframes/<video>/seg_XXX.jpg.
"""
import asyncio

import pytest

from app.core.database import SessionLocal, UPLOADS_DIR, KEYFRAMES_DIR, INDICES_DIR
from app.models.db_models import VideoModel, SegmentModel, JobModel, generate_id
from app.pipeline.ingestion.figures import DefaultFigureDetector
from app.pipeline.ingestion.ocr import DefaultOCREngine
from app.pipeline.orchestrator import PipelineOrchestrator, VIDEO_DELETED_REASON
from app.services.video_service import VideoService


def _make_video_and_job():
    db = SessionLocal()
    try:
        video_id, job_id = generate_id("vid"), generate_id("job")
        path = UPLOADS_DIR / f"{video_id}.mp4"
        path.write_bytes(b"fake")
        db.add(VideoModel(id=video_id, title="Deleted mid-run", filename=path.name,
                          file_path=str(path), status="processing", slide_count=0))
        db.add(JobModel(id=job_id, video_id=video_id, mode="basic", status="queued", progress_percent=0))
        db.commit()
        return video_id, job_id
    finally:
        db.close()


def _delete_through_service(video_id):
    db = SessionLocal()
    try:
        VideoService.delete_video(db=db, video_id=video_id)
    finally:
        db.close()


class _OCRThatReadsKeyframes(DefaultOCREngine):
    """Deletes the video (as DELETE /videos/{id} would) on the first slide, then reads keyframes like real OCR."""

    def __init__(self, video_id):
        self.video_id = video_id
        self.calls = 0

    async def process(self, keyframe_image, slide_index=1):
        self.calls += 1
        if self.calls == 1:
            _delete_through_service(self.video_id)
        with open(keyframe_image, "rb"):  # FileNotFoundError once the keyframe dir is gone
            pass
        return await super().process(keyframe_image, slide_index)


class _OCRThatDeletesQuietly(DefaultOCREngine):
    def __init__(self, video_id):
        self.video_id = video_id
        self.done = False

    async def process(self, keyframe_image, slide_index=1):
        if not self.done:
            self.done = True
            _delete_through_service(self.video_id)
        return await super().process(keyframe_image, slide_index)


class _CountingFigures(DefaultFigureDetector):
    calls = 0

    async def process(self, keyframe_image, slide_index=1):
        self.calls += 1
        return await super().process(keyframe_image, slide_index)


def _assert_nothing_left(video_id, job_id):
    db = SessionLocal()
    try:
        assert db.query(VideoModel).filter(VideoModel.id == video_id).first() is None
        assert db.query(SegmentModel).filter(SegmentModel.video_id == video_id).count() == 0
        assert db.query(JobModel).filter(JobModel.id == job_id).first() is None  # cascaded with the video
    finally:
        db.close()
    assert not (KEYFRAMES_DIR / video_id).exists()
    assert not (INDICES_DIR / video_id).exists()


@pytest.mark.integration
def test_delete_during_ocr_does_not_crash_with_file_not_found():
    video_id, job_id = _make_video_and_job()
    orch = PipelineOrchestrator(ocr=_OCRThatReadsKeyframes(video_id))
    # Before the fix this raised FileNotFoundError (and then StaleDataError on the job update).
    asyncio.run(orch.run_ingestion_pipeline(video_id=video_id, job_id=job_id))
    _assert_nothing_left(video_id, job_id)


@pytest.mark.integration
def test_delete_is_noticed_between_stages_and_later_stages_are_skipped():
    video_id, job_id = _make_video_and_job()
    figures = _CountingFigures()
    orch = PipelineOrchestrator(ocr=_OCRThatDeletesQuietly(video_id), figures=figures)
    asyncio.run(orch.run_ingestion_pipeline(video_id=video_id, job_id=job_id))
    assert figures.calls == 0
    _assert_nothing_left(video_id, job_id)


@pytest.mark.integration
def test_cancelled_job_row_that_survives_is_marked_with_reason():
    video_id, job_id = _make_video_and_job()
    db = SessionLocal()
    try:
        PipelineOrchestrator._finish_cancelled_ingestion(db, video_id, job_id, RuntimeError("gone"))
        db.expire_all()
        job = db.query(JobModel).filter(JobModel.id == job_id).first()
        assert job.status == "failed"
        assert job.error == VIDEO_DELETED_REASON
        assert job.finished_at is not None
    finally:
        db.close()


@pytest.mark.integration
def test_ocr_error_keeps_the_video_searchable_with_what_was_indexed():
    """Progressive indexing: a failing later stage ends the job as completed_with_errors."""
    video_id, job_id = _make_video_and_job()

    class _BrokenOCR(DefaultOCREngine):
        async def process(self, keyframe_image, slide_index=1):
            raise ValueError("ocr exploded")

    asyncio.run(PipelineOrchestrator(ocr=_BrokenOCR()).run_ingestion_pipeline(video_id=video_id, job_id=job_id))
    db = SessionLocal()
    try:
        job = db.query(JobModel).filter(JobModel.id == job_id).first()
        assert job.status == "completed_with_errors" and "ocr exploded" in job.error
        video = db.query(VideoModel).filter(VideoModel.id == video_id).first()
        assert video.status == "ready"
        assert "ocr" not in video.indexed_modalities and "asr" in video.indexed_modalities
        stages = {st.stage: st for st in job.stages}
        assert stages["ocr"].status == "failed" and "ocr exploded" in stages["ocr"].error
        assert stages["transcribing"].status == "done"
    finally:
        db.close()


@pytest.mark.integration
def test_segmentation_errors_still_fail_the_job():
    """Nothing is searchable before segments exist, so a segmenter error fails the job."""
    from app.pipeline.ingestion.segmenter import DefaultVisualSegmenter

    video_id, job_id = _make_video_and_job()

    class _BrokenSegmenter(DefaultVisualSegmenter):
        async def process(self, *args, **kwargs):
            raise ValueError("segmenter exploded")

    with pytest.raises(ValueError):
        asyncio.run(PipelineOrchestrator(segmenter=_BrokenSegmenter()).run_ingestion_pipeline(video_id=video_id, job_id=job_id))
    db = SessionLocal()
    try:
        job = db.query(JobModel).filter(JobModel.id == job_id).first()
        assert job.status == "failed" and "segmenter exploded" in job.error
        stages = {st.stage: st for st in job.stages}
        assert stages["segmenting"].status == "failed"
    finally:
        db.close()
