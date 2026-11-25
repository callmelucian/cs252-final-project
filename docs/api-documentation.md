# API Documentation: Prompt-Guided Lecture Video Navigation

> **Base URL**: `/api/v1`  
> **Backend Framework**: FastAPI (Python)  
> **Frontend Framework**: React (TypeScript / JavaScript)  
> **Specification Version**: `1.0.0`  
> **Data Format**: JSON (`application/json`) / Multipart Form (`multipart/form-data`)

---

## Table of Contents

1. [Overview & Standards](#1-overview--standards)
2. [Data Models & Types](#2-data-models--types)
3. [Video & Corpus Management](#3-video--corpus-management)
   - [Upload Video](#31-upload-video)
   - [List Videos](#32-list-videos)
   - [Get Video Details](#33-get-video-details)
   - [Delete Video](#34-delete-video)
   - [Create Corpus](#35-create-corpus)
   - [List Corpora](#36-list-corpora)
   - [Video Metadata Endpoints](#37-video-metadata-endpoints)
4. [Asynchronous Job Orchestration](#4-asynchronous-job-orchestration)
   - [Get Job Status](#41-get-job-status)
   - [Reindex Video](#42-reindex-video)
5. [Search & Navigation Engine](#5-search--navigation-engine)
   - [Execute Search Query](#51-execute-search-query)
6. [Media Streaming & Static Assets](#6-media-streaming--static-assets)
   - [Stream Video](#61-stream-video)
   - [Get Keyframe Thumbnail](#62-get-keyframe-thumbnail)
7. [Error Handling & Standard Error Codes](#7-error-handling--standard-error-codes)

---

## 1. Overview & Standards

All API requests and responses adhere to standard REST conventions:
- **Success Responses**: Return HTTP `200 OK`, `201 Created`, `202 Accepted`, or `204 No Content`.
- **Validation Errors**: Return HTTP `422 Unprocessable Entity` with field-level breakdowns.
- **Client & Server Errors**: Return standard error envelopes with machine-readable error codes.
- **Asynchronous Execution**: Long-running multimodal tasks (speech-to-text, OCR, vector embedding) return `202 Accepted` with a `job_id` for polling.
- **Video Playback**: Media stream endpoints support HTTP `Range` headers (`206 Partial Content`) for instant timeline scrubbing.
- **Auth & CORS**: there is no user authentication (single-user course demo). Browser origins allowed by CORS come from `CORS_ORIGINS`; admin/dev-only endpoints are disabled unless `ENABLE_ADMIN_ENDPOINTS=1`.

---

## 2. Data Models & Types

### 2.1 Common Enumerations
```typescript
type VideoStatus = "processing" | "ready" | "failed";

type JobStage = 
  | "queued" 
  | "segmenting" 
  | "transcribing" 
  | "ocr" 
  | "figure_detection" 
  | "indexing" 
  | "completed" 
  | "failed";

type FigureType = 
  | "chart" 
  | "diagram" 
  | "image" 
  | "table" 
  | "equation" 
  | "code";

type SearchModality = "ocr" | "asr" | "visual";
// ocr: query terms occur in the slide text (OCR + recognised formulas)
// asr: query terms occur in the segment's speech transcript (shown as "Audio" in the UI)
// visual: dense (SigLIP2) similarity or a requested figure type matched
```

### 2.2 Standard Error Envelope
```json
{
  "detail": {
    "code": "VIDEO_NOT_FOUND",
    "message": "The requested video ID 'vid_abc123' does not exist."
  }
}
```

---

## 3. Video & Corpus Management

### 3.1 Upload Video

Upload an individual lecture video file to trigger background indexing.

- **Method**: `POST`
- **Path**: `/videos/upload`
- **Content-Type**: `multipart/form-data`

#### Request Body (Multipart Form)
| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `file` | Binary | Yes | Video file: `.mp4`, `.mkv`, `.mov` or `.webm` (extension checked, case-insensitive). Max size: `MAX_UPLOAD_BYTES` (default 1 GiB = 1073741824 bytes, the same as nginx `client_max_body_size 1G` in `frontend/nginx.conf`; raise both together). |
| `title` | String | No | Display name (defaults to original filename if omitted). |
| `corpus_id` | String | No | Optional corpus/folder ID to assign this video to. |

There is a single ingestion pipeline (no basic/deep modes); a `mode` field, if sent, is ignored.
The file is streamed to disk; stream metadata (duration, fps, resolution) is read with OpenCV.

#### Response (`202 Accepted`)
```json
{
  "video_id": "vid_9f8a2c1b",
  "title": "Stanford CS231n - Lecture 9 CNN Architectures",
  "job_id": "job_e7d23a10",
  "status": "queued",
  "message": "Video uploaded successfully. Offline preprocessing initiated."
}
```

#### Errors
- `400 VIDEO_UNSUPPORTED_FORMAT` — extension not in the allowed list.
- `413 VIDEO_TOO_LARGE` — file larger than `MAX_UPLOAD_BYTES` (nothing is stored). Behind nginx, files above 1 GiB are rejected by nginx with a plain 413 first.
- `404 CORPUS_NOT_FOUND` — `corpus_id` does not exist.

---

### 3.2 List Videos

Retrieve a paginated list of uploaded videos.

- **Method**: `GET`
- **Path**: `/videos`
- **Query Parameters**:
  - `corpus_id` (string, optional): Filter by collection.
  - `status` (string, optional): Filter by status (`ready`, `processing`, `failed`).
  - `limit` (integer, default: 20, max: 100): Page limit.
  - `offset` (integer, default: 0): Page offset.

#### Response (`200 OK`)
```json
{
  "total": 1,
  "items": [
    {
      "video_id": "vid_9f8a2c1b",
      "title": "Stanford CS231n - Lecture 9 CNN Architectures",
      "duration": 4820.5,
      "status": "ready",
      "slide_count": 52,
      "corpus_id": "corp_ml_course_2026",
      "created_at": "2026-10-31T14:00:00Z",
      "updated_at": "2026-10-31T14:08:12Z",
      "latest_job": {
        "job_id": "job_e7d23a10",
        "status": "completed",
        "progress_percent": 100,
        "detail_message": "Video preprocessing and indexing completed successfully.",
        "error": null
      }
    }
  ]
}
```

`latest_job` is the video's most recent ingestion job (or `null`), so a client can resume
polling `GET /jobs/{job_id}` for videos that are still `processing` after a page reload.
Results are ordered newest first; fetch further pages with `offset` until `total` is reached.

---

### 3.3 Get Video Details

Fetch comprehensive metadata and segment breakdown for a single video.

- **Method**: `GET`
- **Path**: `/videos/{video_id}`

#### Response (`200 OK`)
```json
{
  "video_id": "vid_9f8a2c1b",
  "title": "Stanford CS231n - Lecture 9 CNN Architectures",
  "duration": 4820.5,
  "status": "ready",
  "resolution": "1920x1080",
  "fps": 30.0,
  "corpus_id": "corp_ml_course_2026",
  "slide_count": 52,
  "segments": [
    {
      "segment_id": "seg_4c1d9e2a",
      "start_time": 0.0,
      "end_time": 45.2,
      "keyframe_thumbnail_url": "/api/v1/media/keyframes/vid_9f8a2c1b/seg_4c1d9e2a.jpg",
      "ocr_text_preview": "CS231n: Convolutional Neural Networks for Visual Recognition...",
      "has_figures": false
    },
    {
      "segment_id": "seg_77b0f3c5",
      "start_time": 45.2,
      "end_time": 128.0,
      "keyframe_thumbnail_url": "/api/v1/media/keyframes/vid_9f8a2c1b/seg_77b0f3c5.jpg",
      "ocr_text_preview": "Agenda: AlexNet, VGG, GoogLeNet, ResNet...",
      "has_figures": true
    }
  ],
  "created_at": "2026-10-31T14:00:00Z"
}
```

---

### 3.4 Delete Video

Deletes a video, its indexes, extracted thumbnails, and associated assets. An ingestion job still
running for the video notices the delete and stops.

- **Method**: `DELETE`
- **Path**: `/videos/{video_id}`

#### Response (`204 No Content`)
*No response body.* `404 VIDEO_NOT_FOUND` if the video does not exist.

---

### 3.5 Create Corpus

Create a named collection/folder to group multiple lecture videos.

- **Method**: `POST`
- **Path**: `/corpora`
- **Content-Type**: `application/json`

#### Request Body
```json
{
  "name": "CS231n Computer Vision 2026",
  "description": "Stanford winter quarter lecture series on deep learning for vision"
}
```

#### Response (`201 Created`)
```json
{
  "corpus_id": "corp_ml_course_2026",
  "name": "CS231n Computer Vision 2026",
  "description": "Stanford winter quarter lecture series on deep learning for vision",
  "video_count": 0,
  "created_at": "2026-11-01T15:00:00Z"
}
```

---

### 3.6 List Corpora

- **Method**: `GET`
- **Path**: `/corpora`

#### Response (`200 OK`)
```json
{
  "total": 1,
  "items": [
    {
      "corpus_id": "corp_ml_course_2026",
      "name": "CS231n Computer Vision 2026",
      "description": "Stanford winter quarter lecture series on deep learning for vision",
      "video_count": 14,
      "created_at": "2026-11-01T15:00:00Z"
    }
  ]
}
```

---

### 3.7 Video Metadata Endpoints

All four live under `/videos/{video_id}/metadata` and return `404 VIDEO_NOT_FOUND` for an unknown video.

| Method & Path | Purpose | Response |
| :--- | :--- | :--- |
| `GET /videos/{video_id}/metadata` | Full technical metadata: stream info plus, per segment, OCR blocks (bboxes, formulas), figures, ASR words with timestamps. | `200` `VideoMetadataDetail` |
| `POST /videos/{video_id}/metadata/extract` | Re-read stream metadata (duration, fps, resolution, frame count, file size) from the stored file with OpenCV and save it. | `200` `VideoStreamMetadata`; `404 FILE_NOT_FOUND` if the file is missing |
| `GET /videos/{video_id}/metadata/export` | Export the canonical `metadata.json` (schema `1.0.0`: segments with `start`, `end`, `keyframe`, `keyframe_hash`, `ocr`, `figures`, `asr_transcript`, `asr_words`). Also written to `METADATA_DIR/<video_id>.json` after each ingestion. | `200` `CanonicalVideoMetadata` |
| `POST /videos/{video_id}/metadata/import` | **Admin/dev only.** Replace the video's segments with a canonical `metadata.json` body and rebuild its indices, bypassing ingestion. | `200` `{status, video_id, slide_count, duration, warning, message}`; `403 ADMIN_ENDPOINTS_DISABLED` unless `ENABLE_ADMIN_ENDPOINTS=1` |

`VideoStreamMetadata`:
```json
{ "duration": 4820.5, "fps": 30.0, "width": 1920, "height": 1080, "resolution": "1920x1080", "frame_count": 144615, "file_size_bytes": 524288000 }
```

---

## 4. Asynchronous Job Orchestration

### 4.1 Get Job Status

Poll the execution status of a background ingestion (indexing) job.

- **Method**: `GET`
- **Path**: `/jobs/{job_id}`

Stages and their `progress_percent`: `queued` 0 → `segmenting` 20 → `transcribing` 40 (segmentation
and ASR run concurrently) → `ocr` 60 (OCR, formulas and figure detection per slide) → `indexing` 95 →
`completed` 100, or `failed` with `error` set. (`figure_detection` exists in the enum but is no longer
reported separately.)

#### Response (`200 OK` - In Progress)
```json
{
  "job_id": "job_e7d23a10",
  "video_id": "vid_9f8a2c1b",
  "status": "transcribing",
  "progress_percent": 40,
  "detail_message": "Running speech-to-text recognition (ASR)...",
  "error": null,
  "started_at": "2026-10-31T14:00:05Z",
  "finished_at": null
}
```

#### Response (`200 OK` - Completed)
```json
{
  "job_id": "job_e7d23a10",
  "video_id": "vid_9f8a2c1b",
  "status": "completed",
  "progress_percent": 100,
  "detail_message": "Video preprocessing and indexing completed successfully.",
  "error": null,
  "started_at": "2026-10-31T14:00:05Z",
  "finished_at": "2026-10-31T14:04:32Z"
}
```

#### Response (`200 OK` - Failed)
```json
{
  "job_id": "job_e7d23a10",
  "video_id": "vid_9f8a2c1b",
  "status": "failed",
  "progress_percent": 60,
  "detail_message": "Running OCR, formula parsing and figure detection on slide keyframes...",
  "error": "<exception message from the failing stage>",
  "started_at": "2026-10-31T14:00:05Z",
  "finished_at": null
}
```

`404 JOB_NOT_FOUND` for an unknown job (also once its video was deleted).

---

### 4.2 Reindex Video

Re-embed a video's stored segment text (and keyframes) with the current embedder and rebuild its
FAISS and BM25 indices, **without** re-running segmentation, ASR or OCR (e.g. to migrate old 384-d
indices to SigLIP2 768-d). This is the only rebuild endpoint: `POST /videos/{video_id}/reprocess` and
the basic/deep modes were removed. `backend/scripts/reindex.py` does the same for every video.

- **Method**: `POST`
- **Path**: `/videos/{video_id}/reindex`
- **Body**: none

#### Response (`200 OK`)
```json
{
  "video_id": "vid_9f8a2c1b",
  "segments_indexed": 52,
  "previous_embedding_dim": 384,
  "embedding_dim": 768
}
```

`404 VIDEO_NOT_FOUND` for an unknown video.

---

## 5. Search & Navigation Engine

### 5.1 Execute Search Query

Query one video, several videos, or a corpus using natural language.

- **Method**: `POST`
- **Path**: `/search`
- **Content-Type**: `application/json`

#### Request Body
```json
{
  "query": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers, compared with 6 other models?",
  "target": {
    "type": "videos",
    "ids": ["vid_9f8a2c1b", "vid_1a2b3c4d"]
  },
  "max_results": 10,
  "min_confidence": 0.40,
  "enable_vlm_verification": true
}
```

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `query` | String | Yes | Natural-language prompt from the user. |
| `target.type` | String | Yes | `"video"` (one video), `"videos"` (several videos, ranked together) or `"corpus"` (every video in a corpus). |
| `target.id` | String | For `video` / `corpus` | The video or corpus ID. |
| `target.ids` | String[] | For `videos` | Non-empty list of video IDs. Unknown IDs are skipped. |
| `max_results` | Integer | No | Max number of hits to return (default: `5`, max: `20`). |
| `min_confidence` | Float | No | Minimum confidence threshold from `0.0` to `1.0` (default: `0.40`). |
| `enable_vlm_verification`| Boolean | No | Verify ranked candidates with the Gemini verifier (default: `true`). |

A missing `id`/`ids` for the chosen type is a `422` validation error. If no target video exists, the
response is `200` with no hits.

#### How the query is applied
- `parsed_schema.topic` is the prompt minus parsed constraints; it drives dense retrieval and the relevance gate.
- `on_screen_text` (text in quotes) boosts slides whose OCR contains that phrase (×1.25).
- `figure_type` boosts slides containing that figure type (×1.20); it does not filter.
- `temporal` (`"first half"` / `"second half"`, only from explicit phrases such as "in the second half", "towards the end of the lecture", "at the beginning") keeps only segments whose midpoint lies in that half of their video.
- Every field reported in `parsed_schema` is applied; there are no other constraint fields.

---

#### Response (`200 OK` - Matches Found)
```json
{
  "query": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers, compared with 6 other models?",
  "parsed_schema": {
    "raw_prompt": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers, compared with 6 other models?",
    "topic": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers, compared with 6 other models?",
    "on_screen_text": null,
    "figure_type": "chart",
    "temporal": null
  },
  "results_count": 2,
  "hits": [
    {
      "hit_rank": 1,
      "video_id": "vid_9f8a2c1b",
      "video_title": "Stanford CS231n - Lecture 9 CNN Architectures",
      "segment_id": "seg_4c1d9e2a",
      "timestamp": 774.0,
      "end_timestamp": 820.0,
      "confidence": 0.94,
      "reason": "Matched bar chart labeled with ILSVRC winners comparing 7 models, with explicit on-screen text '19 layers' for VGG.",
      "matched_modalities": ["ocr", "asr", "visual"],
      "keyframe_thumbnail_url": "/api/v1/media/keyframes/vid_9f8a2c1b/seg_4c1d9e2a.jpg",
      "slide_snippet": "ILSVRC 2014 Winners: VGG (19 layers) Top-5 error...",
      "speech_snippet": "If we look at this comparison across the 7 models, VGG with 19 layers performs..."
    },
    {
      "hit_rank": 2,
      "video_id": "vid_1a2b3c4d",
      "video_title": "Stanford CS231n - Lecture 10 Recap",
      "segment_id": "seg_9e0a6b11",
      "timestamp": 930.0,
      "end_timestamp": 955.0,
      "confidence": 0.81,
      "reason": "Recap slide showing the same comparative bar graph during architectural trade-off discussion.",
      "matched_modalities": ["visual"],
      "keyframe_thumbnail_url": "/api/v1/media/keyframes/vid_1a2b3c4d/seg_9e0a6b11.jpg",
      "slide_snippet": "ILSVRC 2014 Winners (Revisited)",
      "speech_snippet": "Remember back here when we looked at the 19-layer architecture..."
    }
  ]
}
```

---

#### Response (`200 OK` - Out of Corpus / No Confidence Match)
When a prompt refers to content not present in the searched videos, or confidence falls below `min_confidence`:
```json
{
  "query": "At which moment did the professor discuss quantum annealing algorithms?",
  "parsed_schema": {
    "raw_prompt": "At which moment did the professor discuss quantum annealing algorithms?",
    "topic": "At which moment did the professor discuss quantum annealing algorithms?",
    "on_screen_text": null,
    "figure_type": null,
    "temporal": null
  },
  "results_count": 0,
  "hits": []
}
```

---

## 6. Media Streaming & Static Assets

### 6.1 Stream Video

Stream a lecture video. Supports HTTP Range Requests (`206 Partial Content`) so the React video player can seek directly to any timestamp returned by the search engine.

- **Method**: `GET`
- **Path**: `/media/videos/{video_id}`
- **Request Headers**:
  - `Range: bytes={start}-{end}`, `bytes={start}-` or a suffix range `bytes=-{n}` (last *n* bytes). Malformed, non-`bytes` or multi-range headers are ignored and the whole file is returned (`200`).

#### Response (`206 Partial Content`)
- **Headers**:
  - `Content-Range: bytes 0-1048575/524288000`
  - `Accept-Ranges: bytes`
  - `Content-Length: 1048576`
  - `Content-Type: video/mp4`
- **Body**: Binary video chunk. An `end` past the file is clamped to the last byte.

#### Errors
- `416 RANGE_NOT_SATISFIABLE` with `Content-Range: bytes */{file_size}` when `start` ≥ file size or `start` > `end`.
- `404 VIDEO_NOT_FOUND` (unknown video) / `404 FILE_NOT_FOUND` (file missing on disk).

---

### 6.2 Get Keyframe Thumbnail

Retrieve a segment's slide keyframe image for search hit cards.

- **Method**: `GET`
- **Path**: `/media/keyframes/{video_id}/{segment_id}.jpg`

Serves the segment's stored keyframe file (e.g. `KEYFRAMES_DIR/vid_9f8a2c1b/seg_003.jpg`), falling back
to `KEYFRAMES_DIR/{video_id}/{segment_id}.jpg`. Only files inside `KEYFRAMES_DIR` are served.

#### Response (`200 OK`)
- **Headers**:
  - `Content-Type: image/jpeg`
  - `Cache-Control: public, max-age=86400`
- **Body**: Binary JPEG image. `404 KEYFRAME_NOT_FOUND` if there is no such file.

---

## 7. Error Handling & Standard Error Codes

When a non-2xx status code is returned by the application, the JSON body contains a descriptive error payload:

```json
{
  "detail": {
    "code": "ERROR_CODE_STRING",
    "message": "Human readable explanation of the failure."
  }
}
```

### Error Codes (all implemented)

| HTTP Status | Error Code (`detail.code`) | Raised by |
| :--- | :--- | :--- |
| `400 Bad Request` | `VIDEO_UNSUPPORTED_FORMAT` | Upload with an extension other than `.mp4`, `.mkv`, `.mov`, `.webm`. |
| `403 Forbidden` | `ADMIN_ENDPOINTS_DISABLED` | `POST /videos/{id}/metadata/import` while `ENABLE_ADMIN_ENDPOINTS` is not `1`. |
| `404 Not Found` | `VIDEO_NOT_FOUND` | Unknown `video_id` (video, metadata, reindex, delete, stream routes). |
| `404 Not Found` | `CORPUS_NOT_FOUND` | Upload with an unknown `corpus_id`. |
| `404 Not Found` | `JOB_NOT_FOUND` | Unknown `job_id`. |
| `404 Not Found` | `FILE_NOT_FOUND` | The video's file is missing on disk (stream, metadata extract). |
| `404 Not Found` | `KEYFRAME_NOT_FOUND` | No keyframe image for the given segment. |
| `413 Content Too Large` | `VIDEO_TOO_LARGE` | Upload larger than `MAX_UPLOAD_BYTES`. |
| `416 Range Not Satisfiable` | `RANGE_NOT_SATISFIABLE` | Unsatisfiable `Range` header on the stream route. |

Request validation errors use FastAPI's standard `422` body (a list under `detail`, no `code`).
Unhandled exceptions return a plain `500 Internal Server Error`.

#### Example 422 Validation Error
```json
{
  "detail": [
    {
      "type": "less_than_equal",
      "loc": ["body", "min_confidence"],
      "msg": "Input should be less than or equal to 1",
      "input": 1.5
    }
  ]
}
```
