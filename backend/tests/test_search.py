def test_search_matches(client):
    req_payload = {
        "query": "At which moment did the lecturer show a bar graph describing VGG-19?",
        "target": {
            "type": "video",
            "id": "vid_9f8a2c1b"
        },
        "max_results": 5,
        "min_confidence": 0.40,
        "enable_vlm_verification": True
    }
    response = client.post("/api/v1/search", json=req_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["results_count"] == 2
    assert len(data["hits"]) == 2
    assert data["parsed_schema"]["figure_type"] == "chart"
    first_hit = data["hits"][0]
    assert first_hit["hit_rank"] == 1
    assert first_hit["timestamp"] == 774.0
    assert first_hit["confidence"] > 0.90
    assert "visual" in first_hit["matched_modalities"]

def test_search_no_matches(client):
    req_payload = {
        "query": "At which moment did the professor discuss quantum annealing?",
        "target": {
            "type": "video",
            "id": "vid_9f8a2c1b"
        },
        "max_results": 5,
        "min_confidence": 0.40,
        "enable_vlm_verification": True
    }
    response = client.post("/api/v1/search", json=req_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["results_count"] == 0
    assert len(data["hits"]) == 0
