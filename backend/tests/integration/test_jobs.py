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
