def test_get_job_status_success(client):
    response = client.get("/api/v1/jobs/job_e7d23a10")
    assert response.status_code == 200
    data = response.json()
    assert data["job_id"] == "job_e7d23a10"
    assert data["status"] == "transcribing"
    assert data["progress_percent"] == 45
    assert data["error"] is None

def test_get_job_status_not_found(client):
    response = client.get("/api/v1/jobs/job_unknown")
    assert response.status_code == 404
    data = response.json()
    assert data["detail"]["code"] == "JOB_NOT_FOUND"
