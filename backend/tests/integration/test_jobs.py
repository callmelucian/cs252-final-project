import json
def test_get_job_status_success(client):
    # Upload video to create real job
    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("job_test.mp4", b"dummy", "video/mp4")},
        data={"title": "Job Test"},
    )
    job_id = upload_res.json()["job_id"]

    response = client.get(f"/api/v1/jobs/{job_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["job_id"] == job_id
    assert "status" in data
    assert "progress_percent" in data

def test_get_job_status_not_found(client):
    response = client.get("/api/v1/jobs/job_unknown")
    assert response.status_code == 404
    data = response.json()
    assert data["detail"]["code"] == "JOB_NOT_FOUND"


def _sse_events(response):
    events, current = [], {}
    for line in response.iter_lines():
        if not line:
            if current:
                events.append(current)
            current = {}
        elif line.startswith("event: "):
            current["event"] = line[len("event: "):]
        elif line.startswith("data: "):
            current["data"] = json.loads(line[len("data: "):])
    return events


def test_job_status_includes_stages_and_index_state(client):
    upload = client.post(
        "/api/v1/videos/upload",
        files={"file": ("stages.mp4", b"dummy", "video/mp4")},
        data={"title": "Stages"},
    ).json()
    job = client.get(f"/api/v1/jobs/{upload['job_id']}").json()
    assert job["status"] == "completed"
    assert [s["stage"] for s in job["stages"]] == ["segmenting", "visual_indexing", "transcribing", "ocr", "finalizing"]
    assert all(s["status"] == "done" and s["progress_percent"] == 100 for s in job["stages"])
    assert job["searchable"] is True
    assert job["indexed_modalities"] == ["visual", "asr", "ocr"]
    assert job["ocr_slides_indexed"] == job["slide_count"] == 5

    video = client.get(f"/api/v1/videos/{upload['video_id']}").json()
    assert video["searchable"] is True and video["active_job_id"] is None
    listed = next(v for v in client.get("/api/v1/videos").json()["items"] if v["video_id"] == upload["video_id"])
    assert listed["indexed_modalities"] == ["visual", "asr", "ocr"]


def test_job_events_stream_ends_after_completion(client):
    upload = client.post(
        "/api/v1/videos/upload",
        files={"file": ("sse_done.mp4", b"dummy", "video/mp4")},
        data={"title": "SSE done"},
    ).json()
    with client.stream("GET", f"/api/v1/jobs/{upload['job_id']}/events") as res:
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("text/event-stream")
        events = _sse_events(res)
    assert [e["event"] for e in events] == ["progress"]
    assert events[0]["data"]["status"] == "completed"


def test_job_events_stream_sends_each_change(client, monkeypatch):
    import threading
    import time
    from app.core.database import SessionLocal
    from app.models.db_models import JobModel, VideoModel, generate_id
    from app.routers import jobs as jobs_router

    monkeypatch.setattr(jobs_router, "SSE_POLL_S", 0.05)
    vid, job_id = generate_id("vid"), generate_id("job")
    db = SessionLocal()
    db.add(VideoModel(id=vid, title="SSE live", filename="x.mp4", file_path="x.mp4", status="processing"))
    db.add(JobModel(id=job_id, video_id=vid, status="ocr", progress_percent=40))
    db.commit()
    db.close()

    def _advance():
        for status_, pct in (("ocr", 70), ("completed", 100)):
            time.sleep(0.3)
            s = SessionLocal()
            j = s.query(JobModel).filter(JobModel.id == job_id).first()
            j.status, j.progress_percent = status_, pct
            s.commit()
            s.close()

    t = threading.Thread(target=_advance)
    t.start()
    with client.stream("GET", f"/api/v1/jobs/{job_id}/events") as res:
        events = _sse_events(res)
    t.join()
    assert [e["data"]["progress_percent"] for e in events] == [40, 70, 100]
    assert events[-1]["data"]["status"] == "completed"


def test_job_events_unknown_job_is_404(client):
    assert client.get("/api/v1/jobs/job_missing/events").status_code == 404
