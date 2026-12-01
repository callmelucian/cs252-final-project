"""
Item 0: two videos indexed at the same time must not corrupt each other.

Both tests start two ingestions concurrently (asyncio.gather on two
run_ingestion_pipeline calls) and check that each job completes and each video
is searchable with only its own segments.

The second test uses the real PP-StructureV3 OCR and figure stages with only
the Paddle engine faked. Those stages share one process-wide model and a
single-entry "last keyframe" cache (_PPStructureV3Singleton). Two jobs run their
OCR/figure batches in two worker threads at the same time, so before the fix
both threads entered the (non-reentrant) predictor together and could read each
other's cached result.
"""
import asyncio
from collections import OrderedDict
import threading
import time
from types import SimpleNamespace
from pathlib import Path

import pytest

from app.core.database import SessionLocal, UPLOADS_DIR
from app.core.search_index import SearchIndexManager
from app.models.db_models import VideoModel, SegmentModel, JobModel, generate_id
from app.pipeline.ingestion.figures import PPStructureV3FigureDetector
from app.pipeline.ingestion.ocr import PPStructureV3OCREngine, _PPStructureV3Singleton
from app.pipeline.orchestrator import PipelineOrchestrator


@pytest.fixture(autouse=True)
def _allow_two_jobs_at_once(monkeypatch):
    # These tests check two jobs running at the same time; the default is one at a time.
    monkeypatch.setenv("INGESTION_MAX_CONCURRENT_JOBS", "2")


def _make_video_and_job(title: str):
    db = SessionLocal()
    try:
        video_id = generate_id("vid")
        job_id = generate_id("job")
        path = UPLOADS_DIR / f"{video_id}.mp4"
        path.write_bytes(b"fake")
        db.add(VideoModel(id=video_id, title=title, filename=path.name, file_path=str(path),
                          status="processing", slide_count=0))
        db.add(JobModel(id=job_id, video_id=video_id, mode="basic", status="queued", progress_percent=0))
        db.commit()
        return video_id, job_id
    finally:
        db.close()


def _assert_ingested_in_isolation(video_id: str, job_id: str, check_ocr_source: bool = True):
    db = SessionLocal()
    try:
        job = db.query(JobModel).filter(JobModel.id == job_id).first()
        assert job.status == "completed", f"job {job_id} ended as {job.status}: {job.error}"
        segs = db.query(SegmentModel).filter(SegmentModel.video_id == video_id).all()
        assert segs, f"video {video_id} has no segments"
        for s in segs:
            # Keyframes must live under this video's own directory.
            assert video_id in Path(s.keyframe_path).parts
            # OCR text must come from this video's own keyframe.
            assert not check_ocr_source or video_id in (s.ocr_text or ""), (
                f"segment {s.segment_index} of {video_id} got OCR text from another video: {s.ocr_text!r}"
            )
        seg_ids = {s.id for s in segs}
    finally:
        db.close()

    mgr = SearchIndexManager(index_name=video_id)
    assert set(mgr.segment_ids) == seg_ids, "index must hold exactly this video's segments"
    if check_ocr_source:
        hits = mgr.search_lexical(video_id, top_k=50)
        assert hits and {h[0] for h in hits} <= seg_ids


class _FakePaddleEngine:
    """Stands in for the PaddleOCR PPStructureV3 object held by _PPStructureV3Singleton.

    Like the real Paddle predictor it must not be entered by two threads at once;
    overlapping calls raise, which is how the race showed up as a failed job.
    """

    def __init__(self, delay: float = 0.02):
        self.delay = delay
        self.in_use = threading.Lock()
        self.calls = 0

    def predict(self, image):
        if not self.in_use.acquire(blocking=False):
            raise RuntimeError("PP-StructureV3 predictor entered by two threads at once")
        try:
            self.calls += 1
            time.sleep(self.delay)  # inference
            video_id = next(p for p in Path(image).parts if p.startswith("vid_"))  # keyframes: <video_id>/<job_id>/seg_NNN.jpg
            return [SimpleNamespace(markdown=f"{video_id} slide {Path(image).stem}", json={})]
        finally:
            self.in_use.release()


@pytest.fixture
def fake_ppstructure(monkeypatch):
    """Install a fake engine in the real PP-StructureV3 singleton (no paddle needed)."""
    engine = _FakePaddleEngine()
    monkeypatch.setenv("OCR_DEVICE", "cpu")
    monkeypatch.setenv("OCR_FORMULA_MODEL", "S")
    monkeypatch.setattr(_PPStructureV3Singleton, "_engine", engine)
    monkeypatch.setattr(_PPStructureV3Singleton, "_loaded_formula_model", "S")
    monkeypatch.setattr(_PPStructureV3Singleton, "_loaded_device", "cpu")
    monkeypatch.setattr(_PPStructureV3Singleton, "_cache", OrderedDict())
    return engine


async def _ingest_two(orch: PipelineOrchestrator):
    (v1, j1), (v2, j2) = _make_video_and_job("Lecture A"), _make_video_and_job("Lecture B")
    await asyncio.gather(
        orch.run_ingestion_pipeline(video_id=v1, job_id=j1),
        orch.run_ingestion_pipeline(video_id=v2, job_id=j2),
        return_exceptions=True,
    )
    return (v1, j1), (v2, j2)


@pytest.mark.integration
def test_two_concurrent_ingestions_with_mock_stages():
    """All USE_REAL_*=0 stages: indices, keyframe dirs and DB rows stay per video."""
    (v1, j1), (v2, j2) = asyncio.run(_ingest_two(PipelineOrchestrator()))
    _assert_ingested_in_isolation(v1, j1, check_ocr_source=False)
    _assert_ingested_in_isolation(v2, j2, check_ocr_source=False)


@pytest.mark.integration
def test_two_concurrent_ingestions_share_ppstructure_singleton(fake_ppstructure):
    """Real PP-StructureV3 OCR + figure stages (fake Paddle engine) used by two jobs at once."""
    orch = PipelineOrchestrator(ocr=PPStructureV3OCREngine(), figures=PPStructureV3FigureDetector())
    (v1, j1), (v2, j2) = asyncio.run(_ingest_two(orch))
    _assert_ingested_in_isolation(v1, j1)
    _assert_ingested_in_isolation(v2, j2)
    # 5 slides x 2 videos went through the engine exactly once each: the OCR and figure
    # stages share one inference per keyframe even with two jobs interleaving.
    assert fake_ppstructure.calls == 10
