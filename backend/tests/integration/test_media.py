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


def test_keyframe_urls_from_ingestion_resolve(client):
    """Segmenters save keyframes by slide index (seg_001.jpg) while URLs use the DB segment id."""
    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("kf_naming.mp4", b"dummy", "video/mp4")},
        data={"title": "Keyframe Naming"},
    )
    video_id = upload_res.json()["video_id"]
    segments = client.get(f"/api/v1/videos/{video_id}").json()["segments"]
    assert segments, "mock ingestion should create segments"
    for seg in segments:
        assert not seg["keyframe_thumbnail_url"].endswith("/seg_001.jpg")
        res = client.get(seg["keyframe_thumbnail_url"])
        assert res.status_code == 200, seg["keyframe_thumbnail_url"]
        assert res.headers["content-type"] == "image/jpeg"


def test_keyframe_outside_keyframes_dir_is_not_served(client):
    """A segment whose stored keyframe_path points outside KEYFRAMES_DIR is refused."""
    from app.core.database import SessionLocal, DATA_DIR
    from app.models.db_models import SegmentModel

    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("kf_escape.mp4", b"dummy", "video/mp4")},
        data={"title": "Keyframe Escape"},
    )
    video_id = upload_res.json()["video_id"]
    seg_id = client.get(f"/api/v1/videos/{video_id}").json()["segments"][0]["segment_id"]

    outside = DATA_DIR / "outside.jpg"
    Image.new("RGB", (10, 10)).save(str(outside), "JPEG")
    db = SessionLocal()
    try:
        db.query(SegmentModel).filter(SegmentModel.id == seg_id).update({"keyframe_path": str(outside)})
        db.commit()
    finally:
        db.close()

    res = client.get(f"/api/v1/media/keyframes/{video_id}/{seg_id}.jpg")
    assert res.status_code == 404


def test_parse_byte_range_rules():
    import pytest
    from app.routers.media import RangeNotSatisfiable, parse_byte_range

    assert parse_byte_range("bytes=0-9", 1000) == (0, 9)
    assert parse_byte_range("bytes=990-", 1000) == (990, 999)
    assert parse_byte_range("bytes=900-5000", 1000) == (900, 999)
    assert parse_byte_range("bytes=-100", 1000) == (900, 999)  # suffix: last 100 bytes
    assert parse_byte_range("bytes=-5000", 1000) == (0, 999)
    for ignored in ("bytes=500-100", "bytes=abc", "bytes=0-1,5-9", "items=0-9", "bytes=", "bytes=-"):
        assert parse_byte_range(ignored, 1000) is None, ignored
    for unsatisfiable in ("bytes=1000-", "bytes=99999-100000", "bytes=-0"):
        with pytest.raises(RangeNotSatisfiable):
            parse_byte_range(unsatisfiable, 1000)


def test_stream_video_range_edge_cases(client):
    video_bytes = bytes(range(256)) * 4  # 1024 bytes
    video_id = client.post(
        "/api/v1/videos/upload",
        files={"file": ("range_edges.mp4", video_bytes, "video/mp4")},
    ).json()["video_id"]
    url = f"/api/v1/media/videos/{video_id}"

    suffix = client.get(url, headers={"Range": "bytes=-100"})
    assert suffix.status_code == 206
    assert suffix.headers["Content-Range"] == "bytes 924-1023/1024"
    assert suffix.content == video_bytes[-100:]

    past_end = client.get(url, headers={"Range": "bytes=5000-"})
    assert past_end.status_code == 416
    assert past_end.headers["Content-Range"] == "bytes */1024"

    for ignored in ("bytes=500-100", "bytes=abc", "bytes=0-1,5-9"):
        res = client.get(url, headers={"Range": ignored})
        assert res.status_code == 200, ignored
        assert res.content == video_bytes
        assert res.headers["Content-Length"] == "1024"
