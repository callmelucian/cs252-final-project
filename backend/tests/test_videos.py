def test_upload_video(client):
    file_content = b"fake-video-content"
    response = client.post(
        "/api/v1/videos/upload",
        files={"file": ("lecture_sample.mp4", file_content, "video/mp4")},
        data={"title": "Test Lecture", "mode": "basic"},
    )
    assert response.status_code == 202
    data = response.json()
    assert data["video_id"] == "vid_9f8a2c1b"
    assert data["job_id"] == "job_e7d23a10"
    assert data["status"] == "queued"
    assert data["title"] == "Test Lecture"

def test_list_videos(client):
    response = client.get("/api/v1/videos")
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "items" in data
    assert len(data["items"]) >= 1
    first_item = data["items"][0]
    assert "video_id" in first_item
    assert "slide_count" in first_item

def test_get_video_details_success(client):
    response = client.get("/api/v1/videos/vid_9f8a2c1b")
    assert response.status_code == 200
    data = response.json()
    assert data["video_id"] == "vid_9f8a2c1b"
    assert "segments" in data
    assert len(data["segments"]) == 3

def test_get_video_details_not_found(client):
    response = client.get("/api/v1/videos/vid_non_existent")
    assert response.status_code == 404
    data = response.json()
    assert data["detail"]["code"] == "VIDEO_NOT_FOUND"

def test_delete_video_success(client):
    response = client.delete("/api/v1/videos/vid_9f8a2c1b")
    assert response.status_code == 204

def test_delete_video_not_found(client):
    response = client.delete("/api/v1/videos/vid_unknown")
    assert response.status_code == 404

def test_reprocess_video(client):
    response = client.post(
        "/api/v1/videos/vid_9f8a2c1b/reprocess",
        json={"mode": "deep"},
    )
    assert response.status_code == 202
    data = response.json()
    assert data["job_id"] == "job_b4c911a2"
    assert data["status"] == "queued"
