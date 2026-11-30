"""Metadata import must rebuild the search index the way ingestion does (H5 in the audit)."""
import json

import pytest

from app.core.database import INDICES_DIR


@pytest.fixture(autouse=True)
def _admin_endpoints(monkeypatch):
    monkeypatch.setenv("ENABLE_ADMIN_ENDPOINTS", "1")  # metadata import is admin-only


def _upload(client, title):
    return client.post(
        "/api/v1/videos/upload",
        files={"file": (f"{title}.mp4", b"dummy", "video/mp4")},
        data={"title": title},
    ).json()["video_id"]


def _search_ids(client, video_id, query):
    res = client.post(
        "/api/v1/search",
        json={"query": query, "target": {"type": "video", "id": video_id}, "enable_vlm_verification": False},
    )
    assert res.status_code == 200
    return [(h["timestamp"], h["confidence"]) for h in res.json()["hits"]]


def _index_ids(video_id):
    return json.loads((INDICES_DIR / video_id / "metadata.json").read_text())["segment_ids"]


def test_import_round_trip_keeps_search_results(client):
    video_id = _upload(client, "Round Trip")
    query = "ResNet skip connections"
    before = _search_ids(client, video_id, query)
    assert before, "mock data should match this query"

    export = client.get(f"/api/v1/videos/{video_id}/metadata/export").json()
    assert all("ocr_text" in s for s in export["segments"])
    before_texts = [s["ocr_text"] for s in export["segments"]]

    assert client.post(f"/api/v1/videos/{video_id}/metadata/import", json=export).status_code == 200
    assert _search_ids(client, video_id, query) == before
    after = client.get(f"/api/v1/videos/{video_id}/metadata/export").json()
    assert [s["ocr_text"] for s in after["segments"]] == before_texts


def test_repeated_import_does_not_duplicate_index_entries(client):
    video_id = _upload(client, "Import Twice")
    export = client.get(f"/api/v1/videos/{video_id}/metadata/export").json()
    for _ in range(2):
        assert client.post(f"/api/v1/videos/{video_id}/metadata/import", json=export).status_code == 200
    ids = _index_ids(video_id)
    assert len(ids) == len(export["segments"]) == len(set(ids))


def test_import_into_another_video_gets_fresh_segment_ids(client):
    source = _upload(client, "Import Source")
    target = _upload(client, "Import Target")
    export = client.get(f"/api/v1/videos/{source}/metadata/export").json()

    res = client.post(f"/api/v1/videos/{target}/metadata/import", json=export)
    assert res.status_code == 200

    source_ids = {s["segment_id"] for s in client.get(f"/api/v1/videos/{source}").json()["segments"]}
    target_ids = {s["segment_id"] for s in client.get(f"/api/v1/videos/{target}").json()["segments"]}
    assert len(target_ids) == len(export["segments"])
    assert not source_ids & target_ids
    assert set(_index_ids(target)) == target_ids
    assert _search_ids(client, target, "ResNet skip connections")


def test_older_export_without_ocr_text_still_imports(client):
    video_id = _upload(client, "Old Export")
    export = client.get(f"/api/v1/videos/{video_id}/metadata/export").json()
    for seg in export["segments"]:
        seg.pop("ocr_text")
    assert client.post(f"/api/v1/videos/{video_id}/metadata/import", json=export).status_code == 200
    seg = client.get(f"/api/v1/videos/{video_id}/metadata").json()["segments"][0]
    non_formula = [b["text"] for b in seg["ocr_blocks"] if not b.get("is_formula")]
    assert seg["ocr_text"] == " ".join(non_formula)
