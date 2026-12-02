import asyncio

import pytest

from app.pipeline.notes import study_note
from app.pipeline.notes.study_note import (
    BaseStudyNoteGenerator,
    StudyNoteResult,
    build_study_note_prompt,
    strip_outer_fence,
)
from app.services.mock_pipeline import run_mock_pipeline


@pytest.fixture(autouse=True)
def no_gemini_key(monkeypatch):
    # A developer's backend/.env may hold a real key: tests must never call Gemini.
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)


def _indexed_video(client, title: str) -> str:
    res = client.post(
        "/api/v1/videos/upload",
        files={"file": (f"{title}.mp4", b"dummy video bytes", "video/mp4")},
        data={"title": title},
    )
    assert res.status_code == 202
    body = res.json()
    asyncio.run(run_mock_pipeline(video_id=body["video_id"], job_id=body["job_id"]))
    return body["video_id"]


def _first_hit(client, video_id: str) -> dict:
    res = client.post(
        "/api/v1/search",
        json={"query": "VGG convolutional filters 19 layers", "target": {"type": "video", "id": video_id}},
    )
    assert res.status_code == 200
    hits = res.json()["hits"]
    assert hits
    return hits[0]


def _hit_payload(hit: dict, query: str = "VGG convolutional filters") -> dict:
    return {
        "video_id": hit["video_id"],
        "segment_id": hit["segment_id"],
        "timestamp": hit["timestamp"],
        "end_timestamp": hit["end_timestamp"],
        "query": query,
        "reason": hit["reason"],
        "slide_snippet": hit.get("slide_snippet"),
        "speech_snippet": hit.get("speech_snippet"),
    }


def _new_notebook(client, name: str = "Exam review") -> str:
    res = client.post("/api/v1/notebooks", json={"name": f"  {name}  ", "description": "CNNs"})
    assert res.status_code == 201
    data = res.json()
    assert data["notebook_id"].startswith("nb_")
    assert data["name"] == name
    assert data["item_count"] == 0
    assert data["study_note"] is None
    return data["notebook_id"]


def test_notebook_crud(client):
    nb_id = _new_notebook(client, "Notebook CRUD")

    listed = client.get("/api/v1/notebooks").json()
    assert any(n["notebook_id"] == nb_id for n in listed["items"])

    res = client.patch(f"/api/v1/notebooks/{nb_id}", json={"name": "Renamed"})
    assert res.status_code == 200
    assert res.json()["name"] == "Renamed"
    assert res.json()["description"] == "CNNs"

    assert client.patch(f"/api/v1/notebooks/{nb_id}", json={"name": "   "}).status_code == 422

    assert client.delete(f"/api/v1/notebooks/{nb_id}").status_code == 204
    res = client.get(f"/api/v1/notebooks/{nb_id}")
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "NOTEBOOK_NOT_FOUND"


def test_add_and_remove_moment(client):
    video_id = _indexed_video(client, "Notebook Lecture A")
    hit = _first_hit(client, video_id)
    nb_id = _new_notebook(client)

    res = client.post(f"/api/v1/notebooks/{nb_id}/items", json=_hit_payload(hit))
    assert res.status_code == 201
    item = res.json()
    assert item["video_id"] == video_id
    assert item["video_title"] == "Notebook Lecture A"
    assert item["segment_id"] == hit["segment_id"]
    assert item["keyframe_thumbnail_url"] == f"/api/v1/media/keyframes/{video_id}/{hit['segment_id']}.jpg"
    assert item["query"] == "VGG convolutional filters"

    # The same moment twice is refused.
    dup = client.post(f"/api/v1/notebooks/{nb_id}/items", json=_hit_payload(hit))
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "NOTEBOOK_ITEM_EXISTS"

    detail = client.get(f"/api/v1/notebooks/{nb_id}").json()
    assert detail["item_count"] == 1
    assert [i["item_id"] for i in detail["items"]] == [item["item_id"]]

    assert client.delete(f"/api/v1/notebooks/{nb_id}/items/{item['item_id']}").status_code == 204
    assert client.get(f"/api/v1/notebooks/{nb_id}").json()["item_count"] == 0
    missing = client.delete(f"/api/v1/notebooks/{nb_id}/items/{item['item_id']}")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "NOTEBOOK_ITEM_NOT_FOUND"


def test_add_moment_validation(client):
    video_id = _indexed_video(client, "Notebook Lecture B")
    hit = _first_hit(client, video_id)
    nb_id = _new_notebook(client)

    bad_video = {**_hit_payload(hit), "video_id": "vid_missing"}
    res = client.post(f"/api/v1/notebooks/{nb_id}/items", json=bad_video)
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "VIDEO_NOT_FOUND"

    bad_segment = {**_hit_payload(hit), "segment_id": "seg_missing"}
    res = client.post(f"/api/v1/notebooks/{nb_id}/items", json=bad_segment)
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "SEGMENT_NOT_FOUND"

    backwards = {**_hit_payload(hit), "timestamp": 50.0, "end_timestamp": 10.0}
    assert client.post(f"/api/v1/notebooks/{nb_id}/items", json=backwards).status_code == 422

    res = client.post("/api/v1/notebooks/nb_missing/items", json=_hit_payload(hit))
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "NOTEBOOK_NOT_FOUND"


def test_deleting_video_removes_its_moments(client):
    video_id = _indexed_video(client, "Notebook Lecture C")
    hit = _first_hit(client, video_id)
    nb_id = _new_notebook(client)
    assert client.post(f"/api/v1/notebooks/{nb_id}/items", json=_hit_payload(hit)).status_code == 201

    assert client.delete(f"/api/v1/videos/{video_id}").status_code == 204
    detail = client.get(f"/api/v1/notebooks/{nb_id}").json()
    assert detail["item_count"] == 0
    assert detail["items"] == []


def test_study_note_requires_moments(client):
    nb_id = _new_notebook(client, "Empty notebook")
    res = client.post(f"/api/v1/notebooks/{nb_id}/study-note")
    assert res.status_code == 400
    assert res.json()["detail"]["code"] == "NOTEBOOK_EMPTY"

    res = client.get(f"/api/v1/notebooks/{nb_id}/study-note")
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "STUDY_NOTE_NOT_FOUND"


def test_study_note_without_key_is_an_outline_with_warning(client):
    video_id = _indexed_video(client, "Notebook Lecture D")
    hit = _first_hit(client, video_id)
    nb_id = _new_notebook(client, "Outline notebook")
    assert client.post(f"/api/v1/notebooks/{nb_id}/items", json=_hit_payload(hit)).status_code == 201

    res = client.post(f"/api/v1/notebooks/{nb_id}/study-note")
    assert res.status_code == 200
    note = res.json()
    assert note["ai_generated"] is False
    assert note["engine"] == "offline-outline"
    assert "GEMINI_API_KEY" in note["warning"]
    assert note["item_count"] == 1
    assert note["markdown"].startswith("# Outline notebook")
    assert "## Notebook Lecture D" in note["markdown"]

    # Stored: readable again, and summarised on the notebook.
    again = client.get(f"/api/v1/notebooks/{nb_id}/study-note").json()
    assert again["markdown"] == note["markdown"]
    assert again["warning"] is None
    summary = client.get(f"/api/v1/notebooks/{nb_id}").json()["study_note"]
    assert summary["engine"] == "offline-outline"
    assert summary["item_count"] == 1


class _RecordingGenerator(BaseStudyNoteGenerator):
    def __init__(self):
        self.calls = []

    async def process(self, notebook_name, moments):
        self.calls.append((notebook_name, moments))
        return StudyNoteResult(markdown="# AI note\n", engine="fake-model", ai_generated=True)


def test_study_note_sends_segment_content_in_lecture_order(client, monkeypatch):
    video_id = _indexed_video(client, "Notebook Lecture E")
    segments = client.get(f"/api/v1/videos/{video_id}").json()["segments"]
    assert len(segments) >= 2
    nb_id = _new_notebook(client, "Ordered notebook")
    # Added latest-first; the generator must still get them in lecture order.
    for seg in reversed(segments[:2]):
        payload = {
            "video_id": video_id,
            "segment_id": seg["segment_id"],
            "timestamp": seg["start_time"],
            "end_timestamp": seg["end_time"],
        }
        assert client.post(f"/api/v1/notebooks/{nb_id}/items", json=payload).status_code == 201

    fake = _RecordingGenerator()
    monkeypatch.setattr(study_note, "default_study_note_generator", lambda: fake)
    res = client.post(f"/api/v1/notebooks/{nb_id}/study-note")
    assert res.status_code == 200
    assert res.json()["ai_generated"] is True
    assert res.json()["engine"] == "fake-model"
    assert res.json()["warning"] is None

    (name, moments), = fake.calls
    assert name == "Ordered notebook"
    assert [m.start_time for m in moments] == sorted(s["start_time"] for s in segments[:2])
    assert all(m.video_title == "Notebook Lecture E" for m in moments)
    assert any(m.ocr_text or m.asr_text for m in moments)


def test_prompt_and_fence_helpers():
    from app.pipeline.notes.study_note import StudyNoteMoment

    moments = [
        StudyNoteMoment(video_title="L1", start_time=65, end_time=130, ocr_text="Gradient descent", asr_text="we step downhill", query="gd"),
    ]
    prompt = build_study_note_prompt("Optimisation", moments, image_numbers=[1])
    assert "Moment 1 — lecture \"L1\", 01:05–02:10" in prompt
    assert "Gradient descent" in prompt and "we step downhill" in prompt
    assert "slide image of this moment is attached" in prompt
    assert strip_outer_fence("```markdown\n# Note\nbody\n```") == "# Note\nbody\n"
    assert strip_outer_fence("# Plain\n") == "# Plain\n"


def test_study_note_refused_while_one_is_generating(client):
    from app.services import notebook_service

    video_id = _indexed_video(client, "Notebook Lecture F")
    hit = _first_hit(client, video_id)
    nb_id = _new_notebook(client, "Busy notebook")
    assert client.post(f"/api/v1/notebooks/{nb_id}/items", json=_hit_payload(hit)).status_code == 201

    notebook_service._generating.add(nb_id)
    try:
        res = client.post(f"/api/v1/notebooks/{nb_id}/study-note")
    finally:
        notebook_service._generating.discard(nb_id)
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "STUDY_NOTE_IN_PROGRESS"
