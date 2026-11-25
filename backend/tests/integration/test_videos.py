def test_upload_video(client):
    file_content = b"fake-video-content-for-upload"
    response = client.post(
        "/api/v1/videos/upload",
        files={"file": ("lecture_sample.mp4", file_content, "video/mp4")},
        data={"title": "Test Lecture", "mode": "basic"},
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
        data={"title": "Detail Video", "mode": "basic"},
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

def test_reprocess_video(client):
    # Upload video
    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("reprocess_test.mp4", b"dummy", "video/mp4")},
        data={"title": "Reprocess Target"},
    )
    video_id = upload_res.json()["video_id"]

    response = client.post(
        f"/api/v1/videos/{video_id}/reprocess",
        json={"mode": "deep"},
    )
    assert response.status_code == 202
    data = response.json()
    assert data["video_id"] == video_id
    assert data["job_id"].startswith("job_")
    assert data["status"] == "queued"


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
