"""A slide with no speech in its time window must keep an empty ASR transcript."""
import asyncio

from app.core.database import SessionLocal, UPLOADS_DIR
from app.models.db_models import VideoModel, SegmentModel, JobModel, generate_id
from app.pipeline.ingestion.asr import BaseASREngine
from app.pipeline.ingestion.segmenter import BaseVisualSegmenter, generate_placeholder_keyframe
from app.pipeline.orchestrator import PipelineOrchestrator
from app.schemas.pipeline import ASRResultRecord, SegmentRecord, TimedWordRecord


class _TwoSlides(BaseVisualSegmenter):
    async def process(self, video_path, keyframe_dir, video_id, min_duration=5.0, max_duration=180.0):
        keyframe_dir.mkdir(parents=True, exist_ok=True)
        out = []
        for i in (1, 2):
            kf = keyframe_dir / f"seg_{i:03d}.jpg"
            generate_placeholder_keyframe(str(kf), f"Slide {i}", "", i)
            out.append(SegmentRecord(index=i, start_time=(i - 1) * 30.0, end_time=i * 30.0,
                                     keyframe_path=str(kf), keyframe_hash=f"h{i}"))
        return out


class _SpeechOnlyOnFirstSlide(BaseASREngine):
    async def process(self, audio_input, language="en"):
        words = [TimedWordRecord(word=w, start=float(i), end=float(i) + 0.5, confidence=0.9)
                 for i, w in enumerate(["welcome", "to", "the", "course"])]
        return ASRResultRecord(full_transcript="welcome to the course", words=words)


def test_silent_slide_has_empty_transcript():
    db = SessionLocal()
    try:
        vid, job = generate_id("vid"), generate_id("job")
        path = UPLOADS_DIR / f"{vid}.mp4"
        path.write_bytes(b"fake")
        db.add(VideoModel(id=vid, title="Silent slide", filename=path.name, file_path=str(path), status="processing"))
        db.add(JobModel(id=job, video_id=vid, mode="basic", status="queued", progress_percent=0))
        db.commit()
    finally:
        db.close()

    orch = PipelineOrchestrator(segmenter=_TwoSlides(), asr=_SpeechOnlyOnFirstSlide())
    asyncio.run(orch.run_ingestion_pipeline(video_id=vid, job_id=job))

    db = SessionLocal()
    try:
        segs = db.query(SegmentModel).filter(SegmentModel.video_id == vid).order_by(SegmentModel.segment_index).all()
        assert [s.asr_transcript for s in segs] == ["welcome to the course", ""]
    finally:
        db.close()
