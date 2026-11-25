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
    from app.core.database import KEYFRAMES_DIR

    # Create dummy keyframe
    test_vid = "vid_test_kf"
    test_seg = "seg_test_01"
    kf_dir = KEYFRAMES_DIR / test_vid
    kf_dir.mkdir(parents=True, exist_ok=True)
    kf_file = kf_dir / f"{test_seg}.jpg"

    img = Image.new("RGB", (100, 100), color=(255, 0, 0))
    img.save(str(kf_file), "JPEG")

    # Fetch thumbnail
    res = client.get(f"/api/v1/media/keyframes/{test_vid}/{test_seg}.jpg")
    assert res.status_code == 200
    assert res.headers["content-type"] == "image/jpeg"
    assert "public, max-age=86400" in res.headers.get("cache-control", "")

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
