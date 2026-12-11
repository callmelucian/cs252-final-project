import json
import time
from threading import Event

import numpy as np

from app.core.database import SessionLocal
from app.core.search_index import SearchIndexManager
from app.lecture_outline import service
from app.models.db_models import JobModel, SegmentModel, VideoModel, generate_id
from app.pipeline.ingestion.asr import MOCK_SPEECH_DATA
from app.pipeline.ingestion.ocr import MOCK_OCR_PER_INDEX


def _video(slides, *, status="ready"):
    video_id = generate_id("vid")
    segment_ids = []
    with SessionLocal() as db:
        db.add(VideoModel(id=video_id, title="Outline test", filename="outline.mp4", file_path="outline.mp4",
                          duration=30 * len(slides), status=status, slide_count=len(slides), index_version=1,
                          indexed_modalities='["ocr", "asr"]'))
        db.flush()
        words = MOCK_SPEECH_DATA[0]["words"]
        for index, slide in enumerate(slides):
            segment_id = generate_id("seg")
            segment_ids.append(segment_id)
            db.add(SegmentModel(id=segment_id, video_id=video_id, segment_index=index + 1,
                                start_time=30 * index, end_time=30 * (index + 1), ocr_text=slide,
                                asr_transcript=" ".join(word["word"] for word in words) if not index else "",
                                asr_words_json=json.dumps(words) if not index else "[]"))
        db.commit()
    if slides:
        SearchIndexManager(index_name=video_id).add_segments(
            segment_ids, slides, np.random.default_rng(0).normal(size=(len(slides), 768)).astype(np.float32),
        )
    return video_id


def _final_state(client, path):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        result = client.get(path).json()
        if result["status"] in {"ready", "unavailable", "failed"}:
            return result
        time.sleep(0.025)
    raise AssertionError("The outline worker did not finish")


def test_outline_starts_on_click_and_search_keeps_working(client, monkeypatch):
    algebra = "Eigenvector geometry\nLinear transformation matrix direction vector eigenvalue"
    calculus = "Derivative rules\nDifferentiation function tangent slope gradient derivative"
    video_id = _video([algebra] * 4 + [calculus] * 4)
    path = f"/api/v1/videos/{video_id}/outline"
    worker_started, release_worker = Event(), Event()
    original = service.build_chapters

    def hold_worker(*args):
        worker_started.set()
        assert release_worker.wait(timeout=5)
        return original(*args)

    monkeypatch.setattr(service, "build_chapters", hold_worker)
    assert client.get(path).json()["status"] == "idle"
    assert not worker_started.is_set()
    assert client.post(path).status_code == 202
    try:
        assert worker_started.wait(timeout=5)
        assert client.post(path).json()["status"] == "running"
        search = client.post("/api/v1/search", json={
            "query": "eigenvector geometry", "target": {"type": "video", "id": video_id},
            "min_confidence": 0, "enable_vlm_verification": False,
        })
        assert search.status_code == 200
        assert search.json()["results_count"] > 0
        assert client.get(path).json()["progress"] == 10
    finally:
        release_worker.set()

    outline = _final_state(client, path)
    assert outline["progress"] == 100
    assert outline["sources"] == ["slide"]
    assert [(c["start"], c["end"], c["title"]) for c in outline["chapters"]] == [
        (0, 120, "Eigenvector geometry"), (120, 240, "Derivative rules"),
    ]
    assert client.post(path).json() == outline
    assert all("Welcome" not in moment["text"] for chapter in outline["chapters"] for moment in chapter["moments"])

    edit = {"version": outline["version"], "chapters": [{"title": "Linear algebra review", "start": 0}]}
    merged = client.patch(path, json=edit).json()
    assert merged["chapters"][0]["end"] == 240
    assert merged["chapters"][0]["title"] == "Linear algebra review"
    assert client.get(path).json() == merged
    assert client.patch(path, json=edit).status_code == 409

    with SessionLocal() as db:
        db.add(JobModel(id=generate_id("job"), video_id=video_id, status="completed"))
        db.commit()
    assert client.get(path).json()["status"] == "idle"
    client.post(path)
    assert _final_state(client, path)["version"] == merged["version"] + 1
    assert client.patch(path, json={**edit, "version": merged["version"]}).status_code == 409


def test_outline_waits_for_preprocessing_and_excludes_demo_only_data(client):
    video_id = _video([MOCK_OCR_PER_INDEX[1]["full_text"]], status="processing")
    path = f"/api/v1/videos/{video_id}/outline"
    assert client.post(path).json()["status"] == "waiting"
    with SessionLocal() as db:
        db.get(VideoModel, video_id).status = "ready"
        db.commit()
    assert client.get(path).json()["status"] == "idle"
    client.post(path)
    result = _final_state(client, path)
    assert result["status"] == "unavailable"
    assert result["chapters"] == []


def test_outline_speech_moment_can_be_saved_to_a_notebook(client):
    video_id = _video([""])
    sentence = "Matrix multiplication changes a vector's direction.".split()
    with SessionLocal() as db:
        segment = db.query(SegmentModel).filter_by(video_id=video_id).one()
        segment_id = segment.id
        segment.asr_words_json = json.dumps([
            {"word": word, "start": 5.25 + index, "end": 5.75 + index}
            for index, word in enumerate(sentence)
        ])
        db.commit()
    path = f"/api/v1/videos/{video_id}/outline"
    client.post(path)
    result = _final_state(client, path)
    assert result["status"] == "ready"
    assert result["sources"] == ["speech"]
    chapter = result["chapters"][0]
    moment = chapter["moments"][0]
    assert moment["time"] == 5.25
    assert moment["end_time"] == 10.75
    assert moment["segment_id"] == segment_id

    notebook = client.post("/api/v1/notebooks", json={"name": "Linear algebra"})
    assert notebook.status_code == 201
    notebook_path = f"/api/v1/notebooks/{notebook.json()['notebook_id']}"
    item = {
        "video_id": video_id, "segment_id": moment["segment_id"],
        "timestamp": moment["time"], "end_timestamp": moment["end_time"],
        "reason": chapter["title"], "speech_snippet": moment["text"],
    }
    saved = client.post(f"{notebook_path}/items", json=item)
    assert saved.status_code == 201
    assert saved.json()["timestamp"] == 5.25
    assert saved.json()["query"] is None
    assert saved.json()["speech_snippet"] == " ".join(sentence)
    assert client.post(f"{notebook_path}/items", json=item).status_code == 409
    assert client.get(notebook_path).json()["items"] == [saved.json()]


def test_outline_requires_login_and_video_access(anon_client, make_user_client):
    video_id = _video(["Eigenvector geometry\nLinear transformation matrix eigenvalue"] * 2)
    path = f"/api/v1/videos/{video_id}/outline"
    edit = {"version": 1, "chapters": [{"title": "Intro", "start": 0}]}

    assert anon_client.get(path).status_code == 401
    assert anon_client.post(path).status_code == 401
    assert anon_client.patch(path, json=edit).status_code == 401

    # The test video has no owner, so a regular user may neither see nor edit its outline.
    other = make_user_client("outline_other", "outline-pass-123")
    assert other.get(path).status_code == 404
    assert other.post(path).status_code == 404
    assert other.patch(path, json=edit).status_code == 404
