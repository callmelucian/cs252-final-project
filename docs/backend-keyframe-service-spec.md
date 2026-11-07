# Backend Specification: Keyframe Thumbnail Service
**Feature:** Video Frame Preview for Search Hit Timestamps  
**Target Service:** FastAPI Backend (`backend/`)  
**Target Developer:** Trần Đăng Khoa (Backend Developer)  
**Status:** Ready for Backend Implementation  
**Frontend Status:** Fully Integrated & Awaiting Backend Binary Image Delivery  

---

## 1. Overview & Objective

When the user queries the multimodal agent (e.g., *"Where did the lecturer show the bar graph comparing VGG-19?"*), the backend search response returns one or more `SearchHit` items with `keyframe_thumbnail_url`.

The frontend chat stream renders a visual preview thumbnail for each matched moment. This document specifies the exact endpoint contract, storage schema, and frame extraction pipeline needed in the backend.

---

## 2. API Endpoint Specification

### `GET /api/v1/media/keyframes/{video_id}/{segment_id}.jpg`

Serves the JPEG image of the video frame captured at the segment's starting timestamp.

- **URL Parameters:**
  - `video_id` (string): Unique identifier of the video (e.g. `vid_9f8a2c1b`).
  - `segment_id` (string): ID of the lecture segment/slide (e.g. `seg_012`).
- **Response Headers:**
  - `Content-Type: image/jpeg`
  - `Cache-Control: public, max-age=86400` (keyframes are static once generated)
- **Status Codes:**
  - `200 OK`: Binary image content stream.
  - `404 Not Found`: If `video_id` or `segment_id` does not exist on disk.

---

## 3. Storage Architecture & Directory Structure

Keyframes should be persisted under a dedicated directory on the filesystem (or shared Docker volume):

```
backend/
├── data/
│   ├── lecture_nav.db
│   └── keyframes/
│       ├── vid_9f8a2c1b/
│       │   ├── seg_001.jpg
│       │   ├── seg_002.jpg
│       │   ├── seg_012.jpg
│       │   └── seg_015.jpg
│       └── vid_a1b2c3d4/
│           └── ...
```

---

## 4. Keyframe Extraction Pipeline (Ingestion / Worker)

During video upload preprocessing (Touchpoint A background job), extract one high-quality thumbnail frame per detected slide segment.

### Recommended `ffmpeg` Command
```bash
ffmpeg -ss <timestamp_in_seconds> -i <input_video_path> -vframes 1 -q:v 2 -vf "scale=640:-1" <output_directory>/<segment_id>.jpg
```
*Note: `-vf "scale=640:-1"` downscales to 640px width (maintaining original aspect ratio), which produces crisp ~40KB thumbnails optimized for network delivery.*

### Python Ingestion Helper
```python
import os
import subprocess

def extract_segment_keyframe(
    video_path: str,
    timestamp_secs: float,
    output_dir: str,
    segment_id: str,
) -> str:
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"{segment_id}.jpg")
    
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{timestamp_secs:.2f}",
        "-i", video_path,
        "-vframes", "1",
        "-q:v", "2",
        "-vf", "scale=640:-1",
        output_path,
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return output_path
```

---

## 5. FastAPI Route Implementation

Replace the current placeholder in `backend/app/routers/media.py` (which currently raises `501`) with:

```python
import os
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

router = APIRouter(prefix="/media", tags=["Media"])

KEYFRAMES_DIR = os.getenv("KEYFRAMES_DIR", "data/keyframes")

@router.get(
    "/keyframes/{video_id}/{segment_id}.jpg",
    summary="Get Keyframe Thumbnail",
    response_class=FileResponse,
    responses={
        200: {"content": {"image/jpeg": {}}},
        404: {"description": "Keyframe not found"},
    },
)
def get_keyframe_thumbnail(video_id: str, segment_id: str):
    file_path = os.path.join(KEYFRAMES_DIR, video_id, f"{segment_id}.jpg")
    if not os.path.isfile(file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "KEYFRAME_NOT_FOUND",
                "message": f"Thumbnail for segment '{segment_id}' in video '{video_id}' not found.",
            },
        )
    return FileResponse(file_path, media_type="image/jpeg")
```

---

## 6. Seed Data for Demos & Testing

To test immediately without waiting for long ingestion jobs, create mock keyframes for the Stanford lecture (`vid_9f8a2c1b`):
- `data/keyframes/vid_9f8a2c1b/seg_012.jpg` (VGG 19 Comparison Slide at `12:54` / `774s`)
- `data/keyframes/vid_9f8a2c1b/seg_015.jpg` (Architecture Trade-offs Slide at `15:30` / `930s`)

The frontend automatically requests `/api/v1/media/keyframes/vid_9f8a2c1b/seg_012.jpg` and displays it directly in the chat hit card!
