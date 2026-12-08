"""
Reprocessing must not overwrite the keyframes of the segments that are still live.

Before the fix every run wrote seg_001.jpg, seg_002.jpg, ... into KEYFRAMES_DIR/<video_id>/.
A reprocess overwrote the images of the previous (still searchable) segments, left
higher-numbered files behind when it found fewer slides, and a failed reprocess left
the old segments pointing at the failed run's images.
"""
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.database import KEYFRAMES_DIR, SessionLocal
from app.core.paths import resolve_stored_path
from app.models.db_models import SegmentModel
from app.pipeline.ingestion.segmenter import DefaultVisualSegmenter, generate_placeholder_keyframe
from app.pipeline.orchestrator import default_orchestrator
from main import app
from tests.conftest import authenticate_test_client


class TwoSlideSegmenter(DefaultVisualSegmenter):
    async def process(self, video_path, keyframe_dir, video_id, min_duration=5.0, max_duration=180.0):
        return (await super().process(video_path, keyframe_dir, video_id))[:2]


class FailingSegmenter(DefaultVisualSegmenter):
    async def process(self, video_path, keyframe_dir, video_id, min_duration=5.0, max_duration=180.0):
        keyframe_dir.mkdir(parents=True, exist_ok=True)
        generate_placeholder_keyframe(file_path=str(keyframe_dir / "seg_001.jpg"),
                                      title="Half-written run", subtitle="", color_idx=3)
        raise RuntimeError("scene detection crashed")


def _keyframes(video_id):
    db = SessionLocal()
    try:
        rows = db.query(SegmentModel).filter(SegmentModel.video_id == video_id).all()
        return {r.id: resolve_stored_path(r.keyframe_path, KEYFRAMES_DIR) for r in rows}
    finally:
        db.close()


def _upload(client) -> str:
    res = client.post("/api/v1/videos/upload", files={"file": ("kf.mp4", b"fake video", "video/mp4")})
    assert res.status_code == 202, res.text
    return res.json()["video_id"]


def test_reprocess_replaces_old_keyframes_without_leftovers(client, monkeypatch):
    video_id = _upload(client)
    old = _keyframes(video_id)
    assert len(old) == 5 and all(p.is_file() for p in old.values())

    monkeypatch.setattr(default_orchestrator, "segmenter", TwoSlideSegmenter())
    res = client.post(f"/api/v1/videos/{video_id}/reprocess", json={})
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]

    new = _keyframes(video_id)
    assert len(new) == 2 and all(p.is_file() for p in new.values())
    assert all(p.parent.name == job_id for p in new.values())
    assert not any(p.exists() for p in old.values()), "old keyframes must be removed"
    assert [p.name for p in (KEYFRAMES_DIR / video_id).iterdir()] == [job_id]


def test_failed_reprocess_keeps_the_old_keyframes(client, monkeypatch):
    video_id = _upload(client)
    old = _keyframes(video_id)
    before = {sid: p.read_bytes() for sid, p in old.items()}

    monkeypatch.setattr(default_orchestrator, "segmenter", FailingSegmenter())
    client = authenticate_test_client(
        TestClient(app, raise_server_exceptions=False)  # the failed job re-raises in its background task
    )
    res = client.post(f"/api/v1/videos/{video_id}/reprocess", json={})
    assert res.status_code == 202
    job = client.get(f"/api/v1/jobs/{res.json()['job_id']}").json()
    assert job["status"] == "failed"

    assert _keyframes(video_id) == old
    assert {sid: p.read_bytes() for sid, p in old.items()} == before
    assert not (KEYFRAMES_DIR / video_id / res.json()["job_id"]).exists()
