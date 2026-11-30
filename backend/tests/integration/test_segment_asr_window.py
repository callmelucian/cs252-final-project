"""Each segment's transcript holds only the words spoken inside its time window."""
from unittest.mock import AsyncMock

from app.core.database import SessionLocal
from app.models.db_models import SegmentModel
from app.pipeline.orchestrator import default_orchestrator
from app.schemas.pipeline import ASRResultRecord, TimedWordRecord


def test_silent_segments_get_no_transcript(client):
    asr = AsyncMock()
    asr.process.return_value = ASRResultRecord(
        full_transcript="Welcome everyone to the lecture",
        words=[
            TimedWordRecord(word=w, start=0.5 + i * 0.3, end=0.7 + i * 0.3, confidence=0.9)
            for i, w in enumerate("Welcome everyone to the lecture".split())
        ],
    )
    default_orchestrator.asr = asr  # conftest restores the mock stages after each test

    video_id = client.post(
        "/api/v1/videos/upload",
        files={"file": ("silent.mp4", b"dummy", "video/mp4")},
    ).json()["video_id"]

    db = SessionLocal()
    try:
        segs = (
            db.query(SegmentModel)
            .filter(SegmentModel.video_id == video_id)
            .order_by(SegmentModel.start_time)
            .all()
        )
        assert len(segs) > 1
        assert segs[0].asr_transcript == "Welcome everyone to the lecture"
        for seg in segs[1:]:
            assert seg.asr_transcript == "", (seg.start_time, seg.asr_transcript)
    finally:
        db.close()
