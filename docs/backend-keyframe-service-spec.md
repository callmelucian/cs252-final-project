# Backend Specification: Keyframe Thumbnail Service
**Feature:** Slide keyframe previews for segments and search hits
**Target Service:** FastAPI Backend (`backend/`)
**Status:** Implemented (`backend/app/routers/media.py`, `backend/app/pipeline/ingestion/segmenter.py`)

---

## 1. Overview

Every slide segment found during ingestion has one keyframe image. Search hits
(`SearchHit.keyframe_thumbnail_url`) and video details (`SegmentSummary.keyframe_thumbnail_url`)
point to it; the frontend shows it on result cards (`VideoSearchLayout.tsx`).

---

## 2. API Endpoint

### `GET /api/v1/media/keyframes/{video_id}/{segment_id}.jpg`

- **URL Parameters:**
  - `video_id` (string): e.g. `vid_9f8a2c1b`.
  - `segment_id` (string): the segment's database id, e.g. `seg_4c1d9e2a` (as returned in the API).
- **Lookup:** the route reads the segment's stored `keyframe_path` (e.g. `vid_9f8a2c1b/job_4c2e91aa/seg_003.jpg`,
  relative to `KEYFRAMES_DIR`) and serves that file. If the segment has no stored path it falls back to
  `KEYFRAMES_DIR/<video_id>/<segment_id>.jpg`. Only files inside `KEYFRAMES_DIR` are ever served.
- **Response Headers:** `Content-Type: image/jpeg`, `Cache-Control: public, max-age=86400`.
- **Status Codes:** `200 OK`; `404 KEYFRAME_NOT_FOUND` when no such file exists.

---

## 3. Storage Layout

Keyframes live in `KEYFRAMES_DIR` (default `backend/keyframes/`, `/app/keyframes` in Docker), one
folder per video, named by segment order:

```
backend/
├── data/lecture_nav.db          # SQLite (DATA_DIR)
└── keyframes/                   # KEYFRAMES_DIR
    ├── vid_9f8a2c1b/
    │   ├── seg_001.jpg
    │   ├── seg_002.jpg
    │   └── ...
    └── vid_a1b2c3d4/
        └── ...
```

`segments.keyframe_path` stores the path **relative to `KEYFRAMES_DIR`** (POSIX separators), so the
same database works on a Windows host and in the container. Rows written by older versions with
absolute paths are still resolved (`backend/app/core/paths.py`).

---

## 4. Extraction (ingestion Stage 1)

With `USE_REAL_SEGMENTER=1`, `PySceneDetectVisualSegmenter` detects slide boundaries and grabs one
frame per segment **1 s before the segment end** (so slide animations have settled):

```bash
ffmpeg -y -loglevel error -ss <kf_time> -i <video> -frames:v 1 -q:v 2 <KEYFRAMES_DIR>/<video_id>/<job_id>/seg_NNN.jpg
```

Frames are kept at the **source resolution** (no scaling) because OCR and SigLIP2 run on the same
image. Without ffmpeg, OpenCV `VideoCapture` is used. A 64-bit dHash of each keyframe is stored in
`segments.keyframe_hash` (used to reuse OCR for repeated slides).

With `USE_REAL_SEGMENTER=0` (mock stage), 640×360 placeholder images are generated instead.
