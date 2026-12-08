"""A failed or interrupted ingestion must not leave its video 'processing' forever."""
from unittest.mock import AsyncMock

import cv2
import numpy as np
from fastapi.testclient import TestClient

from main import app
from app.core.database import SessionLocal
from app.models.db_models import JobModel, VideoModel
from app.pipeline.orchestrator import INTERRUPTED_REASON, default_orchestrator, fail_interrupted_jobs
from tests.conftest import authenticate_test_client


def _tiny_mp4(path):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 5, (64, 48))
    for i in range(5):
        writer.write(np.full((48, 64, 3), i * 40, np.uint8))
    writer.release()
    return path.read_bytes()


def test_failed_ingestion_marks_video_and_job_failed(tmp_path):
    failing_segmenter = AsyncMock()
    failing_segmenter.process.side_effect = RuntimeError("Ensure file is valid video")
    default_orchestrator.segmenter = failing_segmenter  # conftest restores the mock stages after each test

    client = authenticate_test_client(TestClient(app, raise_server_exceptions=False))
    res = client.post(
        "/api/v1/videos/upload",
        # A decodable file (undecodable ones are refused at upload): the segmenter itself fails.
        files={"file": ("broken.mp4", _tiny_mp4(tmp_path / "v.mp4"), "video/mp4")},
        data={"title": "Broken Upload"},
    )
    assert res.status_code == 202
    video_id, job_id = res.json()["video_id"], res.json()["job_id"]

    job = client.get(f"/api/v1/jobs/{job_id}").json()
    assert job["status"] == "failed"
    assert "valid video" in job["error"]
    assert job["finished_at"] is not None
    assert client.get(f"/api/v1/videos/{video_id}").json()["status"] == "failed"
    listed = client.get("/api/v1/videos", params={"status": "failed"}).json()["items"]
    assert video_id in [v["video_id"] for v in listed]


def test_fail_interrupted_jobs_on_startup(client):
    res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("interrupted.mp4", b"dummy", "video/mp4")},
        data={"title": "Interrupted"},
    )
    video_id, done_job_id = res.json()["video_id"], res.json()["job_id"]

    # Simulate a server that died mid-ingestion: a running job and a processing video.
    db = SessionLocal()
    try:
        db.add(JobModel(id="job_interrupted", video_id=video_id, status="ocr", progress_percent=60))
        db.query(VideoModel).filter(VideoModel.id == video_id).update({"status": "processing"})
        db.commit()
    finally:
        db.close()

    assert fail_interrupted_jobs() >= 1

    job = client.get("/api/v1/jobs/job_interrupted").json()
    assert job["status"] == "failed"
    assert job["error"] == INTERRUPTED_REASON
    assert job["finished_at"] is not None
    assert client.get(f"/api/v1/videos/{video_id}").json()["status"] == "failed"
    # Finished jobs are left alone.
    assert client.get(f"/api/v1/jobs/{done_job_id}").json()["status"] == "completed"


def test_startup_resolves_video_stuck_after_failed_job(client):
    """Data left by older versions: the job failed but the video stayed 'processing'."""
    video_id = client.post(
        "/api/v1/videos/upload",
        files={"file": ("stale.mp4", b"dummy", "video/mp4")},
    ).json()["video_id"]

    db = SessionLocal()
    try:
        db.query(JobModel).filter(JobModel.video_id == video_id).update({"status": "failed"})
        db.query(VideoModel).filter(VideoModel.id == video_id).update({"status": "processing"})
        db.commit()
    finally:
        db.close()

    fail_interrupted_jobs()
    assert client.get(f"/api/v1/videos/{video_id}").json()["status"] == "failed"
