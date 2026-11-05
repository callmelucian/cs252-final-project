def test_create_corpus(client):
    response = client.post(
        "/api/v1/corpora",
        json={
            "name": "Machine Learning 101",
            "description": "Introductory lectures"
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["corpus_id"] == "corp_ml_course_2026"
    assert data["name"] == "Machine Learning 101"
    assert data["video_count"] == 0

def test_list_corpora(client):
    response = client.get("/api/v1/corpora")
    assert response.status_code == 200
    data = response.json()
    assert "total" in data
    assert "items" in data
    assert len(data["items"]) >= 1
