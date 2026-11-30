def test_upload_video(client):
    file_content = b"fake-video-content-for-upload"
    response = client.post(
        "/api/v1/videos/upload",
        files={"file": ("lecture_sample.mp4", file_content, "video/mp4")},
        data={"title": "Test Lecture"},
    )
    assert response.status_code == 202
    data = response.json()
    assert data["video_id"].startswith("vid_")
    assert data["job_id"].startswith("job_")
    assert data["status"] == "queued"
    assert data["title"] == "Test Lecture"

def test_list_videos(client):
    response = client.get("/api/v1/videos")
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "items" in data
    assert data["total"] >= 1
    first_item = data["items"][0]
    assert "video_id" in first_item
    assert "slide_count" in first_item

def test_get_video_details_success(client):
    # Upload a video first to ensure it exists
    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("test_details.mp4", b"content", "video/mp4")},
        data={"title": "Detail Video"},
    )
    video_id = upload_res.json()["video_id"]

    response = client.get(f"/api/v1/videos/{video_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["video_id"] == video_id
    assert data["title"] == "Detail Video"
    assert "segments" in data

def test_get_video_details_not_found(client):
    response = client.get("/api/v1/videos/vid_non_existent")
    assert response.status_code == 404
    data = response.json()
    assert data["detail"]["code"] == "VIDEO_NOT_FOUND"

def test_delete_video_success(client):
    # Upload a video first to delete it
    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("to_delete.mp4", b"dummy", "video/mp4")},
        data={"title": "To Delete"},
    )
    video_id = upload_res.json()["video_id"]

    response = client.delete(f"/api/v1/videos/{video_id}")
    assert response.status_code == 204

    # Verify 404 after deletion
    get_res = client.get(f"/api/v1/videos/{video_id}")
    assert get_res.status_code == 404

def test_delete_video_not_found(client):
    response = client.delete("/api/v1/videos/vid_unknown")
    assert response.status_code == 404

def test_reprocess_video_runs_pipeline(client):
    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("reprocess_runs.mp4", b"dummy", "video/mp4")},
        data={"title": "Reprocess Runs"},
    )
    assert "mode" not in upload_res.json()
    video_id = upload_res.json()["video_id"]

    response = client.post(f"/api/v1/videos/{video_id}/reprocess", json={"effort": "low"})
    assert response.status_code == 202
    data = response.json()
    assert data["video_id"] == video_id
    assert data["job_id"].startswith("job_")
    assert data["job_id"] != upload_res.json()["job_id"]
    assert data["effort"] == "low"

    # TestClient runs background tasks before returning, so the job has finished.
    job = client.get(f"/api/v1/jobs/{data['job_id']}").json()
    assert job["status"] == "completed"
    assert job["progress_percent"] == 100
    assert job["effort"] == "low"
    detail = client.get(f"/api/v1/videos/{video_id}").json()
    assert detail["status"] == "ready"
    assert detail["slide_count"] == len(detail["segments"]) > 0


def test_reprocess_unknown_video_is_404(client):
    res = client.post("/api/v1/videos/vid_missing/reprocess", json={})
    assert res.status_code == 404


def test_reprocess_rejects_unknown_effort(client):
    vid = client.post(
        "/api/v1/videos/upload", files={"file": ("eff.mp4", b"dummy", "video/mp4")}
    ).json()["video_id"]
    assert client.post(f"/api/v1/videos/{vid}/reprocess", json={"effort": "turbo"}).status_code == 422


def test_reprocess_after_completed_with_errors_is_allowed(client):
    from app.core.database import SessionLocal
    from app.models.db_models import JobModel

    vid = client.post(
        "/api/v1/videos/upload", files={"file": ("cwe.mp4", b"dummy", "video/mp4")}
    ).json()["video_id"]
    db = SessionLocal()
    try:
        db.add(JobModel(id="job_cwe_test", video_id=vid, status="completed_with_errors", progress_percent=100))
        db.commit()
    finally:
        db.close()
    assert client.post(f"/api/v1/videos/{vid}/reprocess", json={}).status_code == 202


def test_reprocess_while_job_active_is_409(client):
    from app.core.database import SessionLocal
    from app.models.db_models import JobModel

    vid = client.post(
        "/api/v1/videos/upload", files={"file": ("busy.mp4", b"dummy", "video/mp4")}
    ).json()["video_id"]
    db = SessionLocal()
    try:
        db.add(JobModel(id="job_busy_test", video_id=vid, status="ocr", progress_percent=40))
        db.commit()
    finally:
        db.close()
    res = client.post(f"/api/v1/videos/{vid}/reprocess", json={})
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "JOB_IN_PROGRESS"


def test_list_videos_includes_latest_job(client):
    upload = client.post(
        "/api/v1/videos/upload",
        files={"file": ("latest_job.mp4", b"content", "video/mp4")},
        data={"title": "Latest job"},
    ).json()
    items = client.get("/api/v1/videos", params={"limit": 100}).json()["items"]
    item = next(i for i in items if i["video_id"] == upload["video_id"])
    job = item["latest_job"]
    assert job["job_id"] == upload["job_id"]
    # TestClient runs the background ingestion before returning, so it has finished.
    assert job["status"] == "completed"
    assert job["progress_percent"] == 100


def test_upload_rejects_unsupported_format(client):
    res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("notes.pdf", b"%PDF-1.7", "application/pdf")},
    )
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "VIDEO_UNSUPPORTED_FORMAT"


def test_upload_accepts_allowed_extensions_case_insensitively(client):
    for name in ("a.MKV", "b.mov", "c.webm"):
        res = client.post("/api/v1/videos/upload", files={"file": (name, b"bytes", "video/x-matroska")})
        assert res.status_code == 202, name


def test_upload_enforces_max_size(client, monkeypatch):
    from app.core.database import UPLOADS_DIR

    monkeypatch.setenv("MAX_UPLOAD_BYTES", "10")
    before = set(UPLOADS_DIR.iterdir())
    res = client.post("/api/v1/videos/upload", files={"file": ("big.mp4", b"x" * 11, "video/mp4")})
    assert res.status_code == 413
    assert res.json()["detail"]["code"] == "VIDEO_TOO_LARGE"
    assert set(UPLOADS_DIR.iterdir()) == before  # partial file removed

    res = client.post("/api/v1/videos/upload", files={"file": ("ok.mp4", b"x" * 10, "video/mp4")})
    assert res.status_code == 202
