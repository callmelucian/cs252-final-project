import asyncio
from app.services.mock_pipeline import run_mock_pipeline

def test_search_indexed_video(client):
    # Upload video
    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("search_sample.mp4", b"dummy video bytes", "video/mp4")},
        data={"title": "Stanford CS231n CNNs"},
    )
    video_id = upload_res.json()["video_id"]
    job_id = upload_res.json()["job_id"]

    # Execute mock pipeline to produce segments, keyframes, and index
    asyncio.run(run_mock_pipeline(video_id=video_id, job_id=job_id))

    # Query for VGG
    req_payload = {
        "query": "VGG convolutional filters 19 layers",
        "target": {
            "type": "video",
            "id": video_id,
        },
        "max_results": 5,
        "min_confidence": 0.40,
        "enable_vlm_verification": True,
    }
    response = client.post("/api/v1/search", json=req_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["results_count"] >= 1
    assert len(data["hits"]) >= 1
    first_hit = data["hits"][0]
    assert first_hit["video_id"] == video_id
    assert first_hit["confidence"] >= 0.40
    assert first_hit["keyframe_thumbnail_url"].startswith(f"/api/v1/media/keyframes/{video_id}/")

def test_search_unknown_target(client):
    req_payload = {
        "query": "Quantum computing",
        "target": {
            "type": "video",
            "id": "vid_non_existent",
        },
        "max_results": 5,
        "min_confidence": 0.40,
    }
    response = client.post("/api/v1/search", json=req_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["results_count"] == 0
    assert len(data["hits"]) == 0


def _upload_and_index(client, name: str, title: str) -> str:
    res = client.post(
        "/api/v1/videos/upload",
        files={"file": (name, b"dummy video bytes", "video/mp4")},
        data={"title": title},
    )
    assert res.status_code == 202
    body = res.json()
    asyncio.run(run_mock_pipeline(video_id=body["video_id"], job_id=body["job_id"]))
    return body["video_id"]


def test_search_multiple_videos(client):
    vid_a = _upload_and_index(client, "multi_a.mp4", "Lecture A")
    vid_b = _upload_and_index(client, "multi_b.mp4", "Lecture B")

    response = client.post(
        "/api/v1/search",
        json={
            "query": "VGG convolutional filters 19 layers",
            "target": {"type": "videos", "ids": [vid_a, vid_b, "vid_non_existent"]},
            "max_results": 10,
            "min_confidence": 0.40,
        },
    )
    assert response.status_code == 200
    hit_videos = {h["video_id"] for h in response.json()["hits"]}
    assert hit_videos == {vid_a, vid_b}


def test_search_videos_target_requires_ids(client):
    response = client.post(
        "/api/v1/search",
        json={"query": "anything", "target": {"type": "videos", "ids": []}},
    )
    assert response.status_code == 422
    response = client.post(
        "/api/v1/search",
        json={"query": "anything", "target": {"type": "video"}},
    )
    assert response.status_code == 422
