"""Multi-user authorization (AuthZ) integration tests enforcing strict authentication & isolation."""
import io


def _upload_sample(c, title: str, corpus_id: str | None = None):
    data = {"title": title}
    if corpus_id:
        data["corpus_id"] = corpus_id
    res = c.post(
        "/api/v1/videos/upload",
        files={"file": (f"{title}.mp4", io.BytesIO(b"fake video bytes"), "video/mp4")},
        data=data,
    )
    assert res.status_code == 202, res.text
    return res.json()["video_id"], res.json()["job_id"]


def test_unauthenticated_requests_are_rejected_with_401(client, anon_client):
    corp_id = client.post("/api/v1/corpora", json={"name": "Strict Auth Course"}).json()["corpus_id"]
    vid_id, job_id = _upload_sample(client, "Protected Lecture", corpus_id=corp_id)
    seg_id = client.get(f"/api/v1/videos/{vid_id}").json()["segments"][0]["segment_id"]

    # Public routes stay accessible
    assert anon_client.get("/api/v1/health").status_code == 200
    assert anon_client.get("/api/v1/auth/config").status_code == 200

    # All workspace routes require authentication -> 401 UNAUTHENTICATED
    protected_gets = [
        "/api/v1/videos",
        f"/api/v1/videos/{vid_id}",
        "/api/v1/corpora",
        f"/api/v1/jobs/{job_id}",
        f"/api/v1/jobs/{job_id}/events",
        f"/api/v1/media/videos/{vid_id}",
        f"/api/v1/media/keyframes/{vid_id}/{seg_id}.jpg",
        f"/api/v1/videos/{vid_id}/metadata",
        f"/api/v1/videos/{vid_id}/metadata/export",
        "/api/v1/notebooks",
        "/api/v1/system/info",
        "/api/v1/system/hardware",
    ]
    for path in protected_gets:
        res = anon_client.get(path)
        assert res.status_code == 401, f"Expected 401 on GET {path}, got {res.status_code}"
        assert res.json()["detail"]["code"] == "UNAUTHENTICATED"

    assert (
        anon_client.post("/api/v1/search", json={"query": "VGG", "target": {"type": "video", "id": vid_id}}).status_code
        == 401
    )
    assert anon_client.post("/api/v1/corpora", json={"name": "Nope"}).status_code == 401
    assert anon_client.post("/api/v1/notebooks", json={"name": "Guest"}).status_code == 401
    assert (
        anon_client.post(
            "/api/v1/videos/upload",
            files={"file": ("g.mp4", io.BytesIO(b"x"), "video/mp4")},
        ).status_code
        == 401
    )
    assert anon_client.delete(f"/api/v1/videos/{vid_id}").status_code == 401


def test_private_workspace_isolation_across_users_and_admin(client, make_user_client):
    alice = make_user_client("alice_iso", "alice-pass-123")
    bob = make_user_client("bob_iso", "bob-pass-123")

    # Alice creates a private corpus & video
    corp_res = alice.post("/api/v1/corpora", json={"name": "Alice Private Course"})
    assert corp_res.status_code == 201
    corp_id = corp_res.json()["corpus_id"]

    vid_id, job_id = _upload_sample(alice, "Alice Lecture 1", corpus_id=corp_id)
    details = alice.get(f"/api/v1/videos/{vid_id}").json()
    assert details["can_edit"] is True
    seg_id = details["segments"][0]["segment_id"]

    kf = alice.get(f"/api/v1/media/keyframes/{vid_id}/{seg_id}.jpg")
    assert kf.status_code == 200
    assert "private" in kf.headers.get("cache-control", "")

    # Bob cannot discover, stream, search, or mutate Alice's private video/corpus/job (404 / 0 hits)
    assert vid_id not in [v["video_id"] for v in bob.get("/api/v1/videos").json()["items"]]
    assert corp_id not in [c["corpus_id"] for c in bob.get("/api/v1/corpora").json()["items"]]
    assert bob.get(f"/api/v1/videos/{vid_id}").status_code == 404
    assert bob.get(f"/api/v1/jobs/{job_id}").status_code == 404
    assert bob.get(f"/api/v1/jobs/{job_id}/events").status_code == 404
    assert bob.get(f"/api/v1/media/videos/{vid_id}").status_code == 404
    assert bob.get(f"/api/v1/media/keyframes/{vid_id}/{seg_id}.jpg").status_code == 404
    assert bob.get(f"/api/v1/videos/{vid_id}/metadata").status_code == 404
    assert bob.get(f"/api/v1/videos/{vid_id}/metadata/export").status_code == 404

    s_vid = bob.post("/api/v1/search", json={"query": "VGG", "target": {"type": "video", "id": vid_id}})
    assert s_vid.status_code == 200 and s_vid.json()["results_count"] == 0
    s_corp = bob.post("/api/v1/search", json={"query": "VGG", "target": {"type": "corpus", "id": corp_id}})
    assert s_corp.status_code == 200 and s_corp.json()["results_count"] == 0

    assert bob.patch(f"/api/v1/videos/{vid_id}", json={"title": "Stolen"}).status_code == 404
    assert bob.delete(f"/api/v1/videos/{vid_id}").status_code == 404
    assert bob.post(f"/api/v1/videos/{vid_id}/reprocess", json={}).status_code == 404
    assert bob.post(f"/api/v1/videos/{vid_id}/reindex").status_code == 404
    assert bob.patch(f"/api/v1/corpora/{corp_id}", json={"name": "Stolen"}).status_code == 404

    # Admin sees Alice's private video & can search/manage it
    assert vid_id in [v["video_id"] for v in client.get("/api/v1/videos").json()["items"]]
    assert client.get(f"/api/v1/videos/{vid_id}").status_code == 200
    assert client.post("/api/v1/search", json={"query": "VGG", "target": {"type": "video", "id": vid_id}}).json()["results_count"] >= 1


def test_notebook_isolation_and_upload_policy(client, anon_client, make_user_client, monkeypatch):
    alice = make_user_client("alice_nb", "alice-pass-123")
    bob = make_user_client("bob_nb", "bob-pass-123")

    alice_vid, _ = _upload_sample(alice, "Alice Secret Video")
    alice_nb = alice.post("/api/v1/notebooks", json={"name": "Alice Notebook"}).json()["notebook_id"]

    # Bob gets 404 on Alice's notebook and cannot attach Alice's private video
    assert anon_client.get("/api/v1/notebooks").status_code == 401
    assert bob.get(f"/api/v1/notebooks/{alice_nb}").status_code == 404
    assert bob.delete(f"/api/v1/notebooks/{alice_nb}").status_code == 404
    assert alice_nb not in [n["notebook_id"] for n in bob.get("/api/v1/notebooks").json()["items"]]

    bob_nb = bob.post("/api/v1/notebooks", json={"name": "Bob Notebook"}).json()["notebook_id"]
    steal_attempt = bob.post(
        f"/api/v1/notebooks/{bob_nb}/items",
        json={"video_id": alice_vid, "timestamp": 0.0, "end_timestamp": 10.0},
    )
    assert steal_attempt.status_code == 404

    # Admin can inspect all notebooks when explicitly requested
    admin_all = client.get("/api/v1/notebooks", params={"all_users": True}).json()["items"]
    assert {n["notebook_id"] for n in admin_all} >= {alice_nb, bob_nb}

    # Upload restriction flag: ALLOW_USER_UPLOADS=0 blocks regular users (403) while admin still uploads
    monkeypatch.setenv("ALLOW_USER_UPLOADS", "0")
    denied = alice.post(
        "/api/v1/videos/upload",
        files={"file": ("blocked.mp4", io.BytesIO(b"x"), "video/mp4")},
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "UPLOADS_RESTRICTED"
    _upload_sample(client, "Admin Still Allowed")


def test_hardware_effort_controls_are_admin_only(client, make_user_client, monkeypatch):
    monkeypatch.setenv("HARDWARE_EFFORT", "low")
    alice = make_user_client("alice_hw", "alice-pass-123")

    # Regular users cannot inspect hardware effort levels; admins can.
    hw_user = alice.get("/api/v1/system/hardware")
    assert hw_user.status_code == 403
    assert hw_user.json()["detail"]["code"] == "ADMIN_REQUIRED"
    assert client.get("/api/v1/system/hardware").status_code == 200

    # Regular users cannot override effort on upload (403), but default upload succeeds with HARDWARE_EFFORT.
    denied_upload = alice.post(
        "/api/v1/videos/upload",
        files={"file": ("custom.mp4", io.BytesIO(b"fake video bytes"), "video/mp4")},
        data={"title": "Custom Effort", "effort": "max"},
    )
    assert denied_upload.status_code == 403
    assert denied_upload.json()["detail"]["code"] == "ADMIN_REQUIRED"

    default_upload = alice.post(
        "/api/v1/videos/upload",
        files={"file": ("default.mp4", io.BytesIO(b"fake video bytes"), "video/mp4")},
        data={"title": "Default Effort"},
    )
    assert default_upload.status_code == 202, default_upload.text
    assert default_upload.json()["effort"] == "low"
    vid_id = default_upload.json()["video_id"]

    # Regular users cannot override effort on reprocess (403), while omitted effort uses server default.
    denied_reprocess = alice.post(f"/api/v1/videos/{vid_id}/reprocess", json={"effort": "max"})
    assert denied_reprocess.status_code == 403
    assert denied_reprocess.json()["detail"]["code"] == "ADMIN_REQUIRED"

    ok_reprocess = alice.post(f"/api/v1/videos/{vid_id}/reprocess", json={})
    assert ok_reprocess.status_code == 202, ok_reprocess.text
    assert ok_reprocess.json()["effort"] == "low"

    # Administrators can still set custom effort on upload and reprocess.
    admin_upload = client.post(
        "/api/v1/videos/upload",
        files={"file": ("admin.mp4", io.BytesIO(b"fake video bytes"), "video/mp4")},
        data={"title": "Admin Max", "effort": "max"},
    )
    assert admin_upload.status_code == 202, admin_upload.text
    assert admin_upload.json()["effort"] == "max"
    admin_vid = admin_upload.json()["video_id"]

    admin_reprocess = client.post(f"/api/v1/videos/{admin_vid}/reprocess", json={"effort": "high"})
    assert admin_reprocess.status_code == 202, admin_reprocess.text
    assert admin_reprocess.json()["effort"] == "high"
