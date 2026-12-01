"""
With a real slide segmenter, an upload OpenCV cannot decode is refused right away.

Before the fix such a file was accepted (202) with made-up 1920x1080 / 30 fps / 0 s
metadata, and the job only failed later in the pipeline. The mock segmenter still
accepts any bytes, which demos and the rest of the test suite rely on.
"""
import cv2
import numpy as np

from app.core.database import SessionLocal, UPLOADS_DIR
from app.models.db_models import VideoModel
from app.pipeline.ingestion.segmenter import BaseVisualSegmenter
from app.pipeline.orchestrator import default_orchestrator


class RealSegmenterStandIn(BaseVisualSegmenter):
    """Any non-mock segmenter: the upload must then be a decodable video."""

    async def process(self, video_path, keyframe_dir, video_id, min_duration=5.0, max_duration=180.0):
        raise AssertionError("not reached in these tests")


def _tiny_mp4(path):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 5, (64, 48))
    for i in range(5):
        writer.write(np.full((48, 64, 3), i * 40, np.uint8))
    writer.release()
    return path.read_bytes()


def test_unreadable_upload_is_refused_with_a_real_segmenter(client, monkeypatch):
    monkeypatch.setattr(default_orchestrator, "segmenter", RealSegmenterStandIn())
    before_files = set(UPLOADS_DIR.iterdir())
    db = SessionLocal()
    try:
        before_rows = db.query(VideoModel).count()
    finally:
        db.close()

    res = client.post("/api/v1/videos/upload", files={"file": ("broken.mp4", b"not a video", "video/mp4")})

    assert res.status_code == 400, res.text
    assert res.json()["detail"]["code"] == "VIDEO_UNREADABLE"
    assert set(UPLOADS_DIR.iterdir()) == before_files, "the rejected file must not stay on disk"
    db = SessionLocal()
    try:
        assert db.query(VideoModel).count() == before_rows
    finally:
        db.close()


def test_decodable_upload_is_accepted_with_a_real_segmenter(client, monkeypatch, tmp_path):
    data = _tiny_mp4(tmp_path / "ok.mp4")
    monkeypatch.setattr(default_orchestrator, "segmenter", RealSegmenterStandIn())
    # Accepting is all this test checks; keep the pipeline from running the stand-in.
    monkeypatch.setattr("app.services.video_service.run_mock_pipeline", lambda **kwargs: None)

    res = client.post("/api/v1/videos/upload", files={"file": ("ok.mp4", data, "video/mp4")})
    assert res.status_code == 202, res.text
