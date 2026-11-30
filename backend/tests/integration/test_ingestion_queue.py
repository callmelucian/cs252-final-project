"""
Concurrent uploads must not stall search, and ingestion jobs wait for a slot.

Before the fix, every ingestion stage ran on the event loop's default executor
(cpu_count + 4 threads), which search also uses for the query embedding and index
loads. ASR holds its thread for the whole job, so a handful of uploads used up the
executor and a search waited until an ingestion finished. Nothing limited how many
jobs ran at once.
"""
import asyncio
import threading

from app.core.database import SessionLocal, UPLOADS_DIR
from app.models.db_models import JobModel, VideoModel, generate_id
from app.pipeline.ingestion.asr import DefaultASREngine
from app.pipeline.orchestrator import QUEUED_WAITING_MESSAGE, PipelineOrchestrator
from app.schemas.search import SearchRequest, SearchTarget


class BlockingASR(DefaultASREngine):
    """Holds its worker thread until released, like a long faster-whisper run."""

    def __init__(self, release: threading.Event, started: threading.Event):
        self.release = release
        self.started = started

    async def process(self, audio_input, language=None):
        self.started.set()
        self.release.wait(timeout=60)
        return await super().process(audio_input=audio_input, language=language)


def _make_video_and_job(title: str):
    db = SessionLocal()
    try:
        video_id, job_id = generate_id("vid"), generate_id("job")
        (UPLOADS_DIR / f"{video_id}.mp4").write_bytes(b"fake")
        db.add(VideoModel(id=video_id, title=title, filename=f"{video_id}.mp4", file_path=f"{video_id}.mp4",
                          status="processing", duration=600.0))
        db.add(JobModel(id=job_id, video_id=video_id, status="queued"))
        db.commit()
        return video_id, job_id
    finally:
        db.close()


def _jobs(job_ids):
    db = SessionLocal()
    try:
        return {j.id: (j.status, j.detail_message) for j in db.query(JobModel).filter(JobModel.id.in_(job_ids))}
    finally:
        db.close()


def test_search_is_not_blocked_by_queued_ingestions(monkeypatch):
    monkeypatch.setenv("INGESTION_MAX_CONCURRENT_JOBS", "1")
    ready_video, ready_job = _make_video_and_job("Already indexed lecture")
    waiting = [_make_video_and_job(f"Upload {i}") for i in range(12)]
    release, started = threading.Event(), threading.Event()
    slow = PipelineOrchestrator(asr=BlockingASR(release, started))

    async def scenario():
        await PipelineOrchestrator().run_ingestion_pipeline(ready_video, ready_job)
        tasks = [asyncio.create_task(slow.run_ingestion_pipeline(v, j)) for v, j in waiting]
        try:
            for _ in range(200):  # the first job reaches its (blocked) ASR stage
                if started.is_set():
                    break
                await asyncio.sleep(0.05)
            assert started.is_set()
            await asyncio.sleep(0.5)

            db = SessionLocal()
            try:
                req = SearchRequest(query="residual skip connections",
                                    target=SearchTarget(type="video", id=ready_video))
                res = await asyncio.wait_for(slow.execute_search(db, req), timeout=10)
            finally:
                db.close()
            assert res.results_count > 0

            states = _jobs([j for _, j in waiting])
            running = [s for s, _ in states.values() if s != "queued"]
            assert len(running) == 1, f"only one job may run at a time, got {running}"
            queued_msgs = {m for s, m in states.values() if s == "queued"}
            assert queued_msgs == {QUEUED_WAITING_MESSAGE}
        finally:
            release.set()
            await asyncio.gather(*tasks)

    asyncio.run(scenario())
    assert {s for s, _ in _jobs([j for _, j in waiting]).values()} == {"completed"}


def test_job_slots_allow_configured_parallelism(monkeypatch):
    monkeypatch.setenv("INGESTION_MAX_CONCURRENT_JOBS", "2")
    pairs = [_make_video_and_job(f"Parallel {i}") for i in range(3)]
    release, started = threading.Event(), threading.Event()
    orch = PipelineOrchestrator(asr=BlockingASR(release, started))

    async def scenario():
        tasks = [asyncio.create_task(orch.run_ingestion_pipeline(v, j)) for v, j in pairs]
        try:
            for _ in range(200):
                running = [s for s, _ in _jobs([j for _, j in pairs]).values() if s != "queued"]
                if len(running) == 2:
                    break
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.3)
            running = [s for s, _ in _jobs([j for _, j in pairs]).values() if s != "queued"]
            assert len(running) == 2
        finally:
            release.set()
            await asyncio.gather(*tasks)

    asyncio.run(scenario())
    assert {s for s, _ in _jobs([j for _, j in pairs]).values()} == {"completed"}
