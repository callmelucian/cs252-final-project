"""Live per-stage progress: the tracker, and progress reported by the real segmenter / ASR engines."""
import asyncio
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.database import SessionLocal
from app.models.db_models import JobModel, JobStageModel, VideoModel, generate_id
from app.pipeline import progress as P
from app.pipeline.ingestion.asr import FasterWhisperASREngine


def _job():
    db = SessionLocal()
    try:
        vid, job = generate_id("vid"), generate_id("job")
        db.add(VideoModel(id=vid, title="t", filename="f.mp4", file_path="f.mp4", status="processing"))
        db.add(JobModel(id=job, video_id=vid, status="queued", progress_percent=0))
        db.commit()
        return vid, job
    finally:
        db.close()


def _rows(job_id):
    db = SessionLocal()
    try:
        job = db.query(JobModel).filter(JobModel.id == job_id).first()
        stages = {r.stage: (r.status, r.done, r.total, r.unit) for r in db.query(JobStageModel).filter(JobStageModel.job_id == job_id)}
        return job, stages
    finally:
        db.close()


def test_tracker_writes_stage_rows_and_weighted_progress():
    _, job_id = _job()
    tr = P.StageTracker(db_factory=SessionLocal, job_id=job_id)
    tr.start(P.SEGMENTING)
    tr.start(P.TRANSCRIBING, total=100.0, unit="s")
    tr.update(P.TRANSCRIBING, 50.0)
    tr.flush(force=True)
    job, stages = _rows(job_id)
    assert set(stages) == set(P.STAGE_ORDER)
    assert stages[P.TRANSCRIBING] == ("running", 50.0, 100.0, "s")
    assert stages[P.OCR][0] == "pending"
    assert job.status == "segmenting"  # legacy field: highest-priority running stage
    assert job.progress_percent == 15  # transcribing half done = 0.5 * 30 of 100

    tr.finish(P.SEGMENTING)
    tr.flush(force=True)
    job, _ = _rows(job_id)
    assert job.status == "transcribing" and job.progress_percent == 30
    assert "Transcribing speech (0:50 / 1:40)" in job.detail_message


def test_tracker_progress_never_moves_backwards():
    _, job_id = _job()
    tr = P.StageTracker(db_factory=SessionLocal, job_id=job_id)
    tr.start(P.OCR, total=10, unit="slides")
    tr.update(P.OCR, 6)
    tr.update(P.OCR, 4)
    tr.update(P.OCR, 99)
    tr.flush(force=True)
    assert _rows(job_id)[1][P.OCR][1] == 10.0  # clamped to total, never below 6


def test_tracker_flush_is_throttled_unless_forced():
    _, job_id = _job()
    tr = P.StageTracker(db_factory=SessionLocal, job_id=job_id, min_interval_s=3600)
    tr.start(P.OCR, total=10, unit="slides")
    tr.flush(force=True)
    tr.update(P.OCR, 5)
    tr.flush()  # within the interval: skipped
    assert _rows(job_id)[1][P.OCR][1] == 0.0
    tr.flush(force=True)
    assert _rows(job_id)[1][P.OCR][1] == 5.0


def test_tracker_survives_a_deleted_job():
    tr = P.StageTracker(db_factory=SessionLocal, job_id="job_does_not_exist")
    tr.start(P.OCR)
    tr.flush(force=True)  # no exception


def test_faster_whisper_reports_transcribed_seconds():
    words = [SimpleNamespace(word=" hi", start=0.0, end=0.5, probability=0.9)]
    segs = [SimpleNamespace(text="hi", end=e, words=words) for e in (10.0, 25.0, 60.0)]
    model = SimpleNamespace(transcribe=lambda *a, **k: (iter(segs), SimpleNamespace(duration=60.0)))
    engine = FasterWhisperASREngine(model_size="small", device="cpu")
    engine._model = model
    seen = []
    asyncio.run(engine.process("a.wav", progress_callback=lambda done, total: seen.append((done, total))))
    assert seen == [(10.0, 60.0), (25.0, 60.0), (60.0, 60.0)]


def _synthetic_lecture(path, seconds=40, fps=10, slide_every=10):
    cv2 = pytest.importorskip("cv2")
    w, h = 160, 90
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]
    for i in range(seconds * fps):
        out.write(np.full((h, w, 3), colors[(i // (slide_every * fps)) % len(colors)], np.uint8))
    out.release()


def test_pyscenedetect_progress_is_monotonic_and_does_not_change_segments(tmp_path):
    pytest.importorskip("scenedetect")
    from app.pipeline.ingestion.segmenter import PySceneDetectVisualSegmenter

    video = tmp_path / "lecture.mp4"
    _synthetic_lecture(video)
    seg = PySceneDetectVisualSegmenter()
    plain = asyncio.run(seg.process(video, tmp_path / "kf_plain", "vid_plain"))
    seen = []
    tracked = asyncio.run(seg.process(video, tmp_path / "kf_tracked", "vid_tracked",
                                      progress_callback=lambda d, t, u, m: seen.append((d, t, u, m))))
    assert [(s.start_time, s.end_time) for s in tracked] == [(s.start_time, s.end_time) for s in plain]
    assert len(plain) == 4
    dones = [d for d, *_ in seen]
    assert dones == sorted(dones) and dones[-1] == pytest.approx(100.0)
    assert {u for _, _, u, _ in seen} == {"%"}
    assert {"Detecting slide changes", "Extracting keyframes"} <= {m for *_, m in seen}
