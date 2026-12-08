"""
POST /videos/{id}/reindex must not block the server and must not race other index writers.

Before the fix the route was async and awaited the embedder once per segment on the
event loop (a SigLIP2 forward pass each with USE_REAL_EMBEDDER=1), so every other
request waited until the reindex ended. It also ran while an ingestion job was
rebuilding the same index, and two reindexes of one video could run at once.
"""
import threading
import time
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.models.db_models import JobModel, generate_id
from app.pipeline.ingestion.embedder import DefaultDenseEmbedder
from app.pipeline.orchestrator import default_orchestrator
from main import app
from tests.conftest import authenticate_test_client


class BlockingEmbedder(DefaultDenseEmbedder):
    def __init__(self, entered: threading.Event, release: threading.Event):
        super().__init__(dimension=768)
        self.entered, self.release = entered, release

    async def process(self, *args, **kwargs):
        self.entered.set()
        self.release.wait(timeout=10)
        return await super().process(*args, **kwargs)


def _upload_ready_video(client) -> str:
    res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("lecture.mp4", b"fake video bytes", "video/mp4")},
        data={"title": "Reindex guard lecture"},
    )
    assert res.status_code == 202, res.text
    video_id = res.json()["video_id"]
    assert client.get(f"/api/v1/videos/{video_id}").json()["status"] == "ready"
    return video_id


def test_reindex_runs_off_the_event_loop_and_only_once_per_video(monkeypatch):
    entered, release = threading.Event(), threading.Event()
    results = {}
    with TestClient(app) as client:
        authenticate_test_client(client)
        video_id = _upload_ready_video(client)
        monkeypatch.setattr(default_orchestrator, "embedder", BlockingEmbedder(entered, release))

        worker = threading.Thread(
            target=lambda: results.setdefault("first", client.post(f"/api/v1/videos/{video_id}/reindex"))
        )
        worker.start()
        try:
            assert entered.wait(5), "reindex never reached the embedder"
            t0 = time.monotonic()
            health = client.get("/api/v1/health")
            health_s = time.monotonic() - t0
            second = client.post(f"/api/v1/videos/{video_id}/reindex")
        finally:
            release.set()
            worker.join(15)

    assert health.status_code == 200
    assert health_s < 2.0, f"a request waited {health_s:.1f}s for the reindex"
    assert second.status_code == 409
    assert second.json()["detail"]["code"] == "REINDEX_IN_PROGRESS"
    assert results["first"].status_code == 200, results["first"].text


def test_reindex_refused_while_a_job_runs(client):
    video_id = _upload_ready_video(client)
    db = SessionLocal()
    try:
        db.add(JobModel(id=generate_id("job"), video_id=video_id, status="ocr",
                        started_at=datetime.now(timezone.utc)))
        db.commit()
    finally:
        db.close()

    res = client.post(f"/api/v1/videos/{video_id}/reindex")
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "JOB_IN_PROGRESS"
