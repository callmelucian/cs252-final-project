import asyncio
from pathlib import Path
import cv2
import numpy as np

from app.core.database import UPLOADS_DIR, METADATA_DIR
from app.services.metadata_extractor import MetadataExtractor
from app.services.mock_pipeline import run_mock_pipeline

def create_synthetic_video(file_path: Path, duration_seconds: int = 1, fps: int = 30, width: int = 640, height: int = 480):
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out = cv2.VideoWriter(str(file_path), fourcc, fps, (width, height))
    total_frames = duration_seconds * fps
    for i in range(total_frames):
        # Draw frame with shifting color
        frame = np.full((height, width, 3), (i * 5) % 255, dtype=np.uint8)
        out.write(frame)
    out.release()

def test_extract_stream_metadata_synthetic_video(tmp_path):
    vid_file = tmp_path / "test_synth.mp4"
    create_synthetic_video(vid_file, duration_seconds=2, fps=30, width=640, height=480)

    meta = MetadataExtractor.extract_stream_metadata(vid_file)
    assert meta.fps == 30.0
    assert meta.duration == 2.0
    assert meta.width == 640
    assert meta.height == 480
    assert meta.resolution == "640x480"
    assert meta.frame_count == 60
    assert meta.file_size_bytes > 0

def test_extract_stream_metadata_fallback(tmp_path):
    dummy_file = tmp_path / "dummy.txt"
    dummy_file.write_bytes(b"not a video file")

    meta = MetadataExtractor.extract_stream_metadata(dummy_file)
    assert meta.duration == 0.0
    assert meta.resolution == "1920x1080"
    assert meta.file_size_bytes == 16

def test_upload_video_with_real_extraction(client, tmp_path):
    # Create synthetic video
    temp_vid = tmp_path / "upload_sample.mp4"
    create_synthetic_video(temp_vid, duration_seconds=1, fps=30, width=1280, height=720)

    with open(temp_vid, "rb") as f:
        video_bytes = f.read()

    response = client.post(
        "/api/v1/videos/upload",
        files={"file": ("upload_sample.mp4", video_bytes, "video/mp4")},
        data={"title": "Extracted Video Test"},
    )
    assert response.status_code == 202
    video_id = response.json()["video_id"]

    # Verify extracted metadata in video details
    get_res = client.get(f"/api/v1/videos/{video_id}")
    assert get_res.status_code == 200
    data = get_res.json()
    assert data["resolution"] == "1280x720"
    assert data["fps"] == 30.0
    assert data["duration"] == 1.0

def test_metadata_endpoints_lifecycle(client, tmp_path, monkeypatch):
    monkeypatch.setenv("ENABLE_ADMIN_ENDPOINTS", "1")
    # 1. Upload video
    temp_vid = tmp_path / "lifecycle_sample.mp4"
    create_synthetic_video(temp_vid, duration_seconds=2, fps=30, width=800, height=600)

    with open(temp_vid, "rb") as f:
        video_bytes = f.read()

    upload_res = client.post(
        "/api/v1/videos/upload",
        files={"file": ("lifecycle.mp4", video_bytes, "video/mp4")},
        data={"title": "Lifecycle Video"},
    )
    video_id = upload_res.json()["video_id"]
    job_id = upload_res.json()["job_id"]

    # Run mock pipeline to produce rich segments and keyframes
    asyncio.run(run_mock_pipeline(video_id=video_id, job_id=job_id))

    # 2. Test GET /videos/{video_id}/metadata
    meta_res = client.get(f"/api/v1/videos/{video_id}/metadata")
    assert meta_res.status_code == 200
    meta_data = meta_res.json()
    assert meta_data["video_id"] == video_id
    assert meta_data["resolution"] == "800x600"
    assert len(meta_data["segments"]) == 5
    first_seg = meta_data["segments"][0]
    assert len(first_seg["ocr_blocks"]) > 0
    assert len(first_seg["asr_words"]) > 0

    # 3. Test POST /videos/{video_id}/metadata/extract
    extract_res = client.post(f"/api/v1/videos/{video_id}/metadata/extract")
    assert extract_res.status_code == 200
    extracted = extract_res.json()
    assert extracted["resolution"] == "800x600"
    assert extracted["fps"] == 30.0

    # 4. Test GET /videos/{video_id}/metadata/export
    export_res = client.get(f"/api/v1/videos/{video_id}/metadata/export")
    assert export_res.status_code == 200
    canonical = export_res.json()
    assert canonical["schema_version"] == "1.0.0"
    assert canonical["video_id"] == video_id
    assert len(canonical["segments"]) == 5

    # Check that metadata file was written to disk
    disk_file = METADATA_DIR / f"{video_id}.json"
    assert disk_file.exists()

    # 5. Test POST /videos/{video_id}/metadata/import
    # Modify title and segment count in canonical and import
    canonical["title"] = "Imported Lecture Video"
    canonical["duration"] = 999.0
    canonical["segments"] = [canonical["segments"][0]]  # Keep only 1 segment

    import_res = client.post(f"/api/v1/videos/{video_id}/metadata/import", json=canonical)
    assert import_res.status_code == 200
    import_data = import_res.json()
    assert import_data["status"] == "success"
    assert import_data["slide_count"] == 1
    assert import_data["duration"] == 999.0
    assert "Importing metadata bypasses normal ingestion pipeline" in import_data["warning"]

    # Verify updated video details
    updated_video = client.get(f"/api/v1/videos/{video_id}").json()
    assert updated_video["title"] == "Imported Lecture Video"
    assert updated_video["duration"] == 999.0
    assert len(updated_video["segments"]) == 1

def test_metadata_not_found(client, monkeypatch):
    monkeypatch.setenv("ENABLE_ADMIN_ENDPOINTS", "1")
    assert client.get("/api/v1/videos/vid_non_existent/metadata").status_code == 404
    assert client.post("/api/v1/videos/vid_non_existent/metadata/extract").status_code == 404
    assert client.get("/api/v1/videos/vid_non_existent/metadata/export").status_code == 404
    assert client.post("/api/v1/videos/vid_non_existent/metadata/import", json={"video_id": "vid_non_existent"}).status_code == 404


def test_metadata_import_is_disabled_by_default(client, monkeypatch):
    monkeypatch.delenv("ENABLE_ADMIN_ENDPOINTS", raising=False)
    res = client.post("/api/v1/videos/vid_any/metadata/import", json={"video_id": "vid_any"})
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "ADMIN_ENDPOINTS_DISABLED"
