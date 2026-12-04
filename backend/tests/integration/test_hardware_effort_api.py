"""Choosing a hardware effort level per upload / reprocess, and its effect on the engines."""
import asyncio

import pytest

from app.core.database import SessionLocal, UPLOADS_DIR
from app.models.db_models import JobModel, VideoModel, generate_id
from app.pipeline.ingestion.asr import DefaultASREngine
from app.pipeline.ingestion.figures import DefaultFigureDetector
from app.pipeline.ingestion.ocr import DefaultOCREngine
from app.pipeline.ingestion.segmenter import DefaultVisualSegmenter
from app.pipeline.orchestrator import PipelineOrchestrator


@pytest.fixture(autouse=True)
def twelve_cpus(monkeypatch):
    monkeypatch.setenv("HARDWARE_CPU_COUNT", "12")
    monkeypatch.delenv("HARDWARE_EFFORT", raising=False)


def test_hardware_endpoint_lists_levels_with_this_machines_threads(client):
    data = client.get("/api/v1/system/hardware").json()
    assert data["cpu_count"] == 12 and data["default_effort"] == "balanced"
    levels = {lv["level"]: lv for lv in data["effort_levels"]}
    assert list(levels) == ["low", "balanced", "high", "max"]
    assert levels["low"]["cpu_threads"] == {"total": 3, "asr": 1, "ocr": 2, "embed": 2, "video": 2}
    assert levels["max"]["cpu_threads"]["total"] == 12
    assert levels["balanced"]["label"] == "Balanced" and levels["balanced"]["cpu_share"] == 0.5


def test_upload_stores_the_chosen_effort(client):
    res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("effort.mp4", b"dummy", "video/mp4")},
        data={"title": "Effort", "effort": "high"},
    ).json()
    assert res["effort"] == "high"
    job = client.get(f"/api/v1/jobs/{res['job_id']}").json()
    assert job["effort"] == "high"
    assert job["cpu_threads"] == {"total": 9, "asr": 4, "ocr": 5, "embed": 5, "video": 5}


def test_upload_without_effort_uses_the_server_default(client, monkeypatch):
    monkeypatch.setenv("HARDWARE_EFFORT", "low")
    res = client.post("/api/v1/videos/upload", files={"file": ("default.mp4", b"dummy", "video/mp4")}).json()
    assert res["effort"] == "low"


def test_unknown_effort_is_rejected(client):
    res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("bad.mp4", b"dummy", "video/mp4")},
        data={"effort": "turbo"},
    )
    assert res.status_code == 422


def test_reprocess_takes_an_effort(client):
    vid = client.post("/api/v1/videos/upload", files={"file": ("re.mp4", b"dummy", "video/mp4")}).json()["video_id"]
    res = client.post(f"/api/v1/videos/{vid}/reprocess", json={"effort": "max"}).json()
    assert res["effort"] == "max"
    assert client.get(f"/api/v1/jobs/{res['job_id']}").json()["cpu_threads"]["total"] == 12


class _Recorder:
    def __init__(self):
        self.seen = {}


def _recording_engines(rec):
    class Seg(DefaultVisualSegmenter):
        async def process(self, video_path, keyframe_dir, video_id, min_duration=5.0, max_duration=180.0, cpu_threads=None):
            rec.seen["video"] = cpu_threads
            return await super().process(video_path, keyframe_dir, video_id, min_duration, max_duration)

    class ASR(DefaultASREngine):
        async def process(self, audio_input, language=None, cpu_threads=None):
            rec.seen["asr"] = cpu_threads
            return await super().process(audio_input, language)

    class OCR(DefaultOCREngine):
        async def process(self, keyframe_image, slide_index=1, cpu_threads=None):
            rec.seen["ocr"] = cpu_threads
            return await super().process(keyframe_image, slide_index)

    class Figs(DefaultFigureDetector):
        async def process(self, keyframe_image, slide_index=1, cpu_threads=None):
            rec.seen["figures"] = cpu_threads
            return await super().process(keyframe_image, slide_index)

    return dict(segmenter=Seg(), asr=ASR(), ocr=OCR(), figures=Figs())


@pytest.mark.parametrize("effort, expected", [
    ("low", {"video": 2, "asr": 1, "ocr": 2, "figures": 2}),
    ("max", {"video": 7, "asr": 5, "ocr": 7, "figures": 7}),
])
def test_ingestion_passes_the_jobs_thread_budget_to_each_engine(effort, expected):
    db = SessionLocal()
    try:
        vid, job = generate_id("vid"), generate_id("job")
        path = UPLOADS_DIR / f"{vid}.mp4"
        path.write_bytes(b"fake")
        db.add(VideoModel(id=vid, title="Budget", filename=path.name, file_path=str(path), status="processing"))
        db.add(JobModel(id=job, video_id=vid, status="queued", progress_percent=0, effort=effort))
        db.commit()
    finally:
        db.close()
    rec = _Recorder()
    asyncio.run(PipelineOrchestrator(**_recording_engines(rec)).run_ingestion_pipeline(video_id=vid, job_id=job))
    assert rec.seen == expected


def test_system_info_reports_pipeline_limits_and_storage(client):
    client.post("/api/v1/videos/upload", files={"file": ("info.mp4", b"0123456789", "video/mp4")})
    info = client.get("/api/v1/system/info").json()
    assert info["max_upload_bytes"] > 0
    assert ".mp4" in info["allowed_extensions"]
    assert info["default_effort"] in {"low", "balanced", "high", "max"}
    stages = {s["stage"]: s for s in info["pipeline"]}
    assert set(stages) == {"segmenter", "asr", "ocr", "figures", "embedder", "verifier"}
    # The test suite runs the mock engines.
    assert stages["asr"]["real"] is False and stages["asr"]["engine"].startswith("Mock")
    assert info["storage"]["videos"] >= 1
    assert info["storage"]["used_bytes"] >= 10
    assert info["storage"]["quota_bytes"] == 5 * 1024 * 1024 * 1024


def test_system_info_respects_storage_quota_env_override(client, monkeypatch):
    monkeypatch.setenv("STORAGE_QUOTA_BYTES", str(2 * 1024 * 1024 * 1024))
    info = client.get("/api/v1/system/info").json()
    assert info["storage"]["quota_bytes"] == 2 * 1024 * 1024 * 1024

    monkeypatch.setenv("STORAGE_QUOTA_BYTES", "invalid")
    info_fallback = client.get("/api/v1/system/info").json()
    assert info_fallback["storage"]["quota_bytes"] == 5 * 1024 * 1024 * 1024
