"""Folder (corpus) management: rename, delete, merge, and moving videos between corpora."""


def _corpus(client, name):
    res = client.post("/api/v1/corpora", json={"name": name})
    assert res.status_code == 201
    return res.json()["corpus_id"]


def _video(client, name, corpus_id=None):
    data = {"title": name}
    if corpus_id:
        data["corpus_id"] = corpus_id
    res = client.post("/api/v1/videos/upload", files={"file": (f"{name}.mp4", b"dummy", "video/mp4")}, data=data)
    assert res.status_code == 202
    return res.json()["video_id"]


def _corpus_of(client, video_id):
    return client.get(f"/api/v1/videos/{video_id}").json()["corpus_id"]


def test_rename_corpus_and_description(client):
    cid = _corpus(client, "Old name")
    res = client.patch(f"/api/v1/corpora/{cid}", json={"name": "  CS 101  -  Discrete Math "})
    assert res.status_code == 200
    assert res.json()["name"] == "CS 101 - Discrete Math"
    assert res.json()["description"] is None

    res = client.patch(f"/api/v1/corpora/{cid}", json={"description": "Fall term"})
    assert res.json()["name"] == "CS 101 - Discrete Math"  # untouched
    assert res.json()["description"] == "Fall term"

    listed = {c["corpus_id"]: c for c in client.get("/api/v1/corpora").json()["items"]}
    assert listed[cid]["name"] == "CS 101 - Discrete Math"


def test_corpus_names_must_not_be_blank(client):
    assert client.post("/api/v1/corpora", json={"name": "   "}).status_code == 422
    cid = _corpus(client, "Keep")
    assert client.patch(f"/api/v1/corpora/{cid}", json={"name": ""}).status_code == 422


def test_update_unknown_corpus_is_404(client):
    res = client.patch("/api/v1/corpora/corp_missing", json={"name": "x"})
    assert res.status_code == 404
    assert res.json()["detail"]["code"] == "CORPUS_NOT_FOUND"


def test_delete_corpus_keeps_videos_uncategorized(client):
    cid = _corpus(client, "To delete")
    vid = _video(client, "kept_video", cid)
    assert client.delete(f"/api/v1/corpora/{cid}").status_code == 204
    assert cid not in {c["corpus_id"] for c in client.get("/api/v1/corpora").json()["items"]}
    assert client.get(f"/api/v1/videos/{vid}").status_code == 200
    assert _corpus_of(client, vid) is None
    assert client.delete(f"/api/v1/corpora/{cid}").status_code == 404


def test_merge_corpus_moves_videos_and_deletes_source(client):
    src, dst = _corpus(client, "Source"), _corpus(client, "Target")
    v1, v2 = _video(client, "m1", src), _video(client, "m2", src)
    v3 = _video(client, "m3", dst)

    res = client.post(f"/api/v1/corpora/{src}/merge", json={"target_corpus_id": dst})
    assert res.status_code == 200
    assert res.json()["corpus_id"] == dst
    assert res.json()["video_count"] == 3
    assert {_corpus_of(client, v) for v in (v1, v2, v3)} == {dst}
    assert src not in {c["corpus_id"] for c in client.get("/api/v1/corpora").json()["items"]}


def test_merge_into_itself_or_unknown_target_fails(client):
    cid = _corpus(client, "Self")
    assert client.post(f"/api/v1/corpora/{cid}/merge", json={"target_corpus_id": cid}).status_code == 400
    res = client.post(f"/api/v1/corpora/{cid}/merge", json={"target_corpus_id": "corp_missing"})
    assert res.status_code == 404
    assert cid in {c["corpus_id"] for c in client.get("/api/v1/corpora").json()["items"]}  # nothing deleted


def test_patch_video_moves_and_renames(client):
    a, b = _corpus(client, "A"), _corpus(client, "B")
    vid = _video(client, "patch_me", a)

    res = client.patch(f"/api/v1/videos/{vid}", json={"corpus_id": b})
    assert res.status_code == 200 and res.json()["corpus_id"] == b
    assert res.json()["title"] == "patch_me"

    res = client.patch(f"/api/v1/videos/{vid}", json={"title": "Renamed lecture"})
    assert res.json()["title"] == "Renamed lecture" and res.json()["corpus_id"] == b  # corpus untouched

    res = client.patch(f"/api/v1/videos/{vid}", json={"corpus_id": None})
    assert res.json()["corpus_id"] is None

    assert client.patch(f"/api/v1/videos/{vid}", json={"corpus_id": "corp_missing"}).status_code == 404
    assert client.patch("/api/v1/videos/vid_missing", json={"title": "x"}).status_code == 404
    assert client.patch(f"/api/v1/videos/{vid}", json={"title": "  "}).status_code == 422


def test_bulk_move_videos(client):
    a, b = _corpus(client, "Bulk A"), _corpus(client, "Bulk B")
    v1, v2 = _video(client, "b1", a), _video(client, "b2")

    res = client.post("/api/v1/videos/move", json={"video_ids": [v1, v2, v1, "vid_missing"], "corpus_id": b})
    assert res.status_code == 200
    assert res.json() == {"corpus_id": b, "moved": 2, "not_found": ["vid_missing"]}
    assert {_corpus_of(client, v) for v in (v1, v2)} == {b}

    res = client.post("/api/v1/videos/move", json={"video_ids": [v1], "corpus_id": None})
    assert res.json()["moved"] == 1 and _corpus_of(client, v1) is None

    assert client.post("/api/v1/videos/move", json={"video_ids": [v2], "corpus_id": "corp_missing"}).status_code == 404
    assert client.post("/api/v1/videos/move", json={"video_ids": []}).status_code == 422
