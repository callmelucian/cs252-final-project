from pathlib import Path
import io
from PIL import Image

def test_stream_video_full_and_range(client):
    # Upload video
    video_bytes = b"0123456789" * 100  # 1000 bytes
    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("stream_sample.mp4", video_bytes, "video/mp4")},
        data={"title": "Stream Test Video"},
    )
    video_id = upload_res.json()["video_id"]

    # 1. Full stream (HTTP 200)
    res_full = client.get(f"/api/v1/media/videos/{video_id}")
    assert res_full.status_code == 200
    assert res_full.headers["Accept-Ranges"] == "bytes"
    assert res_full.content == video_bytes

    # 2. Byte-range stream (HTTP 206)
    res_range = client.get(
        f"/api/v1/media/videos/{video_id}",
        headers={"Range": "bytes=0-9"},
    )
    assert res_range.status_code == 206
    assert res_range.headers["Content-Range"] == "bytes 0-9/1000"
    assert res_range.content == b"0123456789"

def test_stream_video_not_found(client):
    res = client.get("/api/v1/media/videos/vid_non_existent")
    assert res.status_code == 404

def test_keyframe_thumbnail_serving(client):
    from app.core.database import KEYFRAMES_DIR, SessionLocal
    from app.models.db_models import VideoModel

    # Create dummy video record + keyframe file
    test_vid = "vid_test_kf"
    test_seg = "seg_test_01"
    db = SessionLocal()
    try:
        if not db.query(VideoModel).filter(VideoModel.id == test_vid).first():
            db.add(VideoModel(id=test_vid, title="KF Test", filename="kf.mp4", file_path="kf.mp4"))
            db.commit()
    finally:
        db.close()

    kf_dir = KEYFRAMES_DIR / test_vid
    kf_dir.mkdir(parents=True, exist_ok=True)
    kf_file = kf_dir / f"{test_seg}.jpg"

    img = Image.new("RGB", (100, 100), color=(255, 0, 0))
    img.save(str(kf_file), "JPEG")

    # Fetch thumbnail
    res = client.get(f"/api/v1/media/keyframes/{test_vid}/{test_seg}.jpg")
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/jpeg"
    assert "private, max-age=86400" in res.headers.get("cache-control", "")

def test_keyframe_not_found(client):
    res = client.get("/api/v1/media/keyframes/vid_test_kf/non_existent.jpg")
    assert res.status_code == 404


def test_ingested_paths_are_relative_and_thumbnails_served(client):
    from app.core.database import SessionLocal
    from app.models.db_models import SegmentModel, VideoModel

    up = client.post(
        "/api/v1/videos/upload",
        files={"file": ("rel_paths.mp4", b"0123456789", "video/mp4")},
        data={"title": "Relative paths"},
    ).json()
    vid = up["video_id"]
    db = SessionLocal()
    try:
        video = db.query(VideoModel).filter(VideoModel.id == vid).one()
        assert video.file_path == f"{vid}.mp4"
        kf_paths = [s.keyframe_path for s in db.query(SegmentModel).filter(SegmentModel.video_id == vid)]
        assert kf_paths and all(p.startswith(f"{vid}/") and not Path(p).is_absolute() for p in kf_paths)
    finally:
        db.close()

    detail = client.get(f"/api/v1/videos/{vid}").json()
    for seg in detail["segments"]:
        res = client.get(seg["keyframe_thumbnail_url"])
        assert res.status_code == 200
        assert res.headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/v1/media/videos/{vid}").content == b"0123456789"


def test_legacy_absolute_video_path_still_streams(client):
    from app.core.database import SessionLocal, UPLOADS_DIR
    from app.models.db_models import VideoModel

    up = client.post(
        "/api/v1/videos/upload",
        files={"file": ("legacy.mp4", b"legacy-bytes", "video/mp4")},
    ).json()
    vid = up["video_id"]
    db = SessionLocal()
    try:
        video = db.query(VideoModel).filter(VideoModel.id == vid).one()
        video.file_path = rf"C:\old-host\backend\uploads\{vid}.mp4"  # written by an older version on Windows
        db.commit()
    finally:
        db.close()
    assert (UPLOADS_DIR / f"{vid}.mp4").exists()
    assert client.get(f"/api/v1/media/videos/{vid}").content == b"legacy-bytes"


def _upload_bytes(client, data: bytes) -> str:
    return client.post(
        "/api/v1/videos/upload", files={"file": ("range.mp4", data, "video/mp4")}
    ).json()["video_id"]


def test_range_edge_cases(client):
    vid = _upload_bytes(client, b"0123456789")
    url = f"/api/v1/media/videos/{vid}"

    for bad in ("bytes=10-", "bytes=20-30", "bytes=5-2", "bytes=-0"):
        res = client.get(url, headers={"Range": bad})
        assert res.status_code == 416, bad
        assert res.headers["Content-Range"] == "bytes */10"

    res = client.get(url, headers={"Range": "bytes=-3"})  # suffix: last 3 bytes
    assert res.status_code == 206
    assert res.headers["Content-Range"] == "bytes 7-9/10"
    assert res.content == b"789"

    res = client.get(url, headers={"Range": "bytes=8-100"})  # end clamped to the file
    assert res.status_code == 206 and res.content == b"89"

    for ignored in ("bytes=abc", "items=0-1", "bytes=0-1,4-5"):
        res = client.get(url, headers={"Range": ignored})
        assert res.status_code == 200 and res.content == b"0123456789", ignored


def test_keyframe_route_does_not_escape_keyframes_dir(client):
    from app.core.database import SessionLocal
    from app.models.db_models import SegmentModel

    vid = _upload_bytes(client, b"kf")
    db = SessionLocal()
    try:
        seg = db.query(SegmentModel).filter(SegmentModel.video_id == vid).first()
        seg.keyframe_path = "../uploads/" + f"{vid}.mp4"  # tampered row pointing outside
        seg_id = seg.id
        db.commit()
    finally:
        db.close()
    assert client.get(f"/api/v1/media/keyframes/{vid}/{seg_id}.jpg").status_code == 404
    assert client.get(f"/api/v1/media/keyframes/..%2F..%2Fdata/{seg_id}.jpg").status_code == 404


def test_keyframe_of_ingested_segment_is_served(client):
    """The segmenter saves seg_001.jpg, ... but the URL uses the segment id."""
    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("kf_ingested.mp4", b"dummy", "video/mp4")},
        data={"title": "Keyframe Ingested"},
    )
    video_id = upload_res.json()["video_id"]
    segments = client.get(f"/api/v1/videos/{video_id}").json()["segments"]
    assert segments

    for seg in segments:
        res = client.get(seg["keyframe_thumbnail_url"])
        assert res.status_code == 200, seg["keyframe_thumbnail_url"]
        assert res.headers["content-type"] == "image/jpeg"

def test_keyframe_outside_keyframes_dir_is_not_served(client, tmp_path):
    from app.core.database import SessionLocal
    from app.models.db_models import SegmentModel, VideoModel

    outside = tmp_path / "secret.jpg"
    Image.new("RGB", (10, 10)).save(str(outside), "JPEG")

    db = SessionLocal()
    try:
        db.add(VideoModel(id="vid_kf_escape", title="Escape", filename="x.mp4", file_path="x.mp4"))
        db.add(SegmentModel(
            id="seg_kf_escape", video_id="vid_kf_escape", segment_index=1,
            start_time=0.0, end_time=1.0, keyframe_path=str(outside),
        ))
        db.commit()
    finally:
        db.close()

    res = client.get("/api/v1/media/keyframes/vid_kf_escape/seg_kf_escape.jpg")
    assert res.status_code == 404


def test_blocking_media_routes_do_not_run_on_the_event_loop():
    """Routes that only do blocking work (SQLite, file stat) must be plain functions, so
    FastAPI runs them in its threadpool instead of on the event loop."""
    import inspect

    from app.routers import media

    assert not inspect.iscoroutinefunction(media.stream_video)
    assert not inspect.iscoroutinefunction(media.get_keyframe_thumbnail)
