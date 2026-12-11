"""Item 4: consecutive segments with (nearly) identical keyframes reuse OCR + figure results."""
import asyncio

import pytest

from app.core.database import SessionLocal, UPLOADS_DIR
from app.models.db_models import VideoModel, SegmentModel, JobModel, generate_id
from app.pipeline.ingestion.figures import DefaultFigureDetector
from app.pipeline.ingestion.ocr import DefaultOCREngine
from app.pipeline.ingestion.segmenter import BaseVisualSegmenter, generate_placeholder_keyframe
from app.pipeline.orchestrator import PipelineOrchestrator, plan_ocr_reuse, OCR_REUSE_MAX_HAMMING
from app.schemas.pipeline import SegmentRecord

SAME = "f0f0f0f0f0f0f0f0"
ONE_BIT_OFF = "f0f0f0f0f0f0f0f1"
FAR = "0f0f0f0f0f0f0f0f"


class _FixedSegmenter(BaseVisualSegmenter):
    def __init__(self, hashes):
        self.hashes = hashes

    async def process(self, video_path, keyframe_dir, video_id, min_duration=5.0, max_duration=180.0):
        keyframe_dir.mkdir(parents=True, exist_ok=True)
        out = []
        for i, h in enumerate(self.hashes, start=1):
            kf = keyframe_dir / f"seg_{i:03d}.jpg"
            generate_placeholder_keyframe(str(kf), "Same slide", "", 0)
            out.append(SegmentRecord(index=i, start_time=(i - 1) * 30.0, end_time=i * 30.0,
                                     keyframe_path=str(kf), keyframe_hash=h))
        return out


class _CountingOCR(DefaultOCREngine):
    def __init__(self):
        self.calls = 0

    async def process(self, keyframe_image, slide_index=1):
        self.calls += 1
        return await super().process(keyframe_image, slide_index=2)  # a slide with text + a diagram


class _CountingFigures(DefaultFigureDetector):
    def __init__(self):
        self.calls = 0

    async def process(self, keyframe_image, slide_index=1):
        self.calls += 1
        return await super().process(keyframe_image, slide_index=2)


def _ingest(hashes):
    db = SessionLocal()
    try:
        vid, job = generate_id("vid"), generate_id("job")
        path = UPLOADS_DIR / f"{vid}.mp4"
        path.write_bytes(b"fake")
        db.add(VideoModel(id=vid, title="Repeated slides", filename=path.name, file_path=str(path), status="processing"))
        db.add(JobModel(id=job, video_id=vid, mode="basic", status="queued", progress_percent=0))
        db.commit()
    finally:
        db.close()
    ocr, figs = _CountingOCR(), _CountingFigures()
    orch = PipelineOrchestrator(segmenter=_FixedSegmenter(hashes), ocr=ocr, figures=figs)
    asyncio.run(orch.run_ingestion_pipeline(video_id=vid, job_id=job))
    db = SessionLocal()
    try:
        segs = db.query(SegmentModel).filter(SegmentModel.video_id == vid).order_by(SegmentModel.segment_index).all()
        return ocr, figs, [(s.ocr_text, s.figures_json, s.ocr_json) for s in segs]
    finally:
        db.close()


def test_two_identical_keyframes_run_ocr_once():
    ocr, figs, rows = _ingest([SAME, SAME])
    assert ocr.calls == 1
    assert figs.calls == 1
    assert len(rows) == 2 and rows[0] == rows[1]  # second segment got a copy of the first's results
    assert rows[0][0]  # and it is real OCR text


def test_reuse_is_logged(caplog):
    caplog.set_level("INFO", logger="app.pipeline.orchestrator")
    _ingest([SAME, ONE_BIT_OFF, FAR])
    assert any("skipped 1 OCR" in r.getMessage() for r in caplog.records)


def test_different_keyframes_run_ocr_each_time():
    ocr, figs, _ = _ingest([SAME, FAR])
    assert (ocr.calls, figs.calls) == (2, 2)


def test_slide_shown_again_later_is_not_ocrd_twice():
    ocr, figs, _ = _ingest([SAME, FAR, SAME])
    assert (ocr.calls, figs.calls) == (2, 2)


def test_plan_reuse_rules(monkeypatch):
    monkeypatch.delenv("OCR_REUSE_MAX_HAMMING", raising=False)
    assert OCR_REUSE_MAX_HAMMING == 4
    # within 4 bits of the previous one -> reuse (chains back to the slide that was OCR'd)
    assert plan_ocr_reuse([SAME, ONE_BIT_OFF, SAME]) == [None, 0, 0]
    assert plan_ocr_reuse([SAME, FAR, FAR]) == [None, None, 1]
    # A->B->A: a slide shown again later reuses the earlier OCR'd slide
    assert plan_ocr_reuse([SAME, FAR, SAME]) == [None, None, 0]
    assert plan_ocr_reuse([SAME, FAR, ONE_BIT_OFF]) == [None, None, 0]
    # mock / missing hashes never match
    assert plan_ocr_reuse(["hash_vid_001", "hash_vid_001", None, None]) == [None, None, None, None]


@pytest.mark.parametrize("env, expected", [("0", [None, None]), ("-1", [None, None]), ("8", [None, 0])])
def test_threshold_is_overridable_by_env(monkeypatch, env, expected):
    monkeypatch.setenv("OCR_REUSE_MAX_HAMMING", env)
    assert plan_ocr_reuse([SAME, ONE_BIT_OFF]) == expected
