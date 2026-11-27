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
4. [Asynchronous Job Orchestration](#4-asynchronous-job-orchestration)
   - [Get Job Status](#41-get-job-status)
   - [Reprocess Video](#42-reprocess-video)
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

---

## 2. Data Models & Types

### 2.1 Common Enumerations
```typescript
type PreprocessingMode = "basic" | "deep";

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
```

### 2.2 Standard Error Envelope
```json
{
  "detail": {
    "code": "RESOURCE_NOT_FOUND",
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
| `file` | Binary | Yes | Video file (`.mp4`, `.mkv`, `.mov`, `.webm`). Max size: 2 GB. |
| `title` | String | No | Display name (defaults to original filename if omitted). |
| `mode` | String (`PreprocessingMode`) | No | `basic` (default) or `deep`. |
| `corpus_id` | String | No | Optional corpus/folder ID to assign this video to. |

#### Response (`202 Accepted`)
```json
{
  "video_id": "vid_9f8a2c1b",
  "title": "Stanford CS231n - Lecture 9 CNN Architectures",
  "job_id": "job_e7d23a10",
  "mode": "basic",
  "status": "queued",
  "message": "Video uploaded successfully. Offline preprocessing initiated."
}
```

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
      "updated_at": "2026-10-31T14:08:12Z"
    }
  ]
}
```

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
      "segment_id": "seg_001",
      "start_time": 0.0,
      "end_time": 45.2,
      "keyframe_thumbnail_url": "/api/v1/media/keyframes/vid_9f8a2c1b/seg_001.jpg",
      "ocr_text_preview": "CS231n: Convolutional Neural Networks for Visual Recognition...",
      "has_figures": false
    },
    {
      "segment_id": "seg_002",
      "start_time": 45.2,
      "end_time": 128.0,
      "keyframe_thumbnail_url": "/api/v1/media/keyframes/vid_9f8a2c1b/seg_002.jpg",
      "ocr_text_preview": "Agenda: AlexNet, VGG, GoogLeNet, ResNet...",
      "has_figures": true
    }
  ],
  "created_at": "2026-10-31T14:00:00Z"
}
```

---

### 3.4 Delete Video

Deletes a video, its indexes, extracted thumbnails, and associated assets.

- **Method**: `DELETE`
- **Path**: `/videos/{video_id}`

#### Response (`204 No Content`)
*No response body.*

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

## 4. Asynchronous Job Orchestration

### 4.1 Get Job Status

Poll the execution status of background indexing or reprocessing pipelines.

- **Method**: `GET`
- **Path**: `/jobs/{job_id}`

#### Response (`200 OK` - In Progress)
```json
{
  "job_id": "job_e7d23a10",
  "video_id": "vid_9f8a2c1b",
  "status": "transcribing",
  "progress_percent": 45,
  "detail_message": "Running speech-to-text alignment (Segment 23/52)...",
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
  "detail_message": "Preprocessing completed successfully. Video ready for search.",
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
  "progress_percent": 30,
  "detail_message": "Failed during optical character recognition step.",
  "error": "OCR_EXTRACTION_FAILURE: Corrupt video frame detected at timestamp 432.1s",
  "started_at": "2026-10-31T14:00:05Z",
  "finished_at": "2026-10-31T14:02:18Z"
}
```

---

### 4.1a Progressive Indexing: Per-Stage Progress & Partial Search

A video is indexed stage by stage and becomes searchable after each stage. Search results may be incomplete until indexing finishes.

| Stage (`stages[].stage`) | Searchable afterwards with | Progress unit |
|---|---|---|
| `segmenting` | nothing yet (segments, timeline and thumbnails exist) | `%` |
| `visual_indexing` | slide images (`indexed_modalities: ["visual"]`) | `slides` |
| `transcribing` (runs in parallel from the start) | + speech (`"asr"`) | `s` (seconds of audio) |
| `ocr` (published every `OCR_PUBLISH_EVERY_SLIDES` slides / `OCR_PUBLISH_EVERY_S` s) | + slide text, formulas, figures (`"ocr"`) | `slides` |
| `finalizing` | everything; the video becomes `ready` | — |

`GET /jobs/{job_id}` adds these fields (all additive):

```json
{
  "status": "ocr",
  "progress_percent": 58,
  "stages": [
    {"stage": "segmenting", "status": "done", "done": 100, "total": 100, "unit": "%", "progress_percent": 100, "message": "Found 52 slide(s)", "error": null},
    {"stage": "visual_indexing", "status": "done", "done": 52, "total": 52, "unit": "slides", "progress_percent": 100},
    {"stage": "transcribing", "status": "running", "done": 2400, "total": 3600, "unit": "s", "progress_percent": 66},
    {"stage": "ocr", "status": "running", "done": 20, "total": 52, "unit": "slides", "progress_percent": 38},
    {"stage": "finalizing", "status": "pending", "done": 0, "total": null, "unit": null, "progress_percent": 0}
  ],
  "searchable": true,
  "indexed_modalities": ["visual", "ocr"],
  "ocr_slides_indexed": 20,
  "slide_count": 52
}
```

- New `status` values: `visual_indexing`, `finalizing`, and `completed_with_errors`. The last one means a stage after segmentation failed (see `error` and `stages[].error`); the video is `ready` and searchable with what was indexed. A failure during segmentation still ends as `failed`.
- `GET /videos` and `GET /videos/{video_id}` add `searchable`, `indexed_modalities`, `ocr_slides_indexed` and `active_job_id` (the running job, so a client can resume following it after a reload).
- `POST /search` searches processing videos whose `searchable` is true. Each hit adds `partial_index` and `indexed_modalities`; the response adds `warnings: string[]` (e.g. *"'Lecture 3' is still being indexed (searchable so far: slide images, speech); results may be incomplete."*).

### 4.1b Stream Job Progress (Server-Sent Events)

- **Method**: `GET`
- **Path**: `/jobs/{job_id}/events`
- **Response**: `text/event-stream`. An `event: progress` (same body as `GET /jobs/{job_id}`) is sent whenever the job or a stage changes, plus a `: keep-alive` comment every 15 s while nothing changes. The stream ends after the job reaches `completed`, `completed_with_errors` or `failed`; `event: gone` is sent if the job is deleted. Returns `404` for an unknown job.

```text
event: progress
data: {"job_id": "job_e7d23a10", "status": "ocr", "progress_percent": 58, "stages": [...], ...}
```

Browser clients can use `new EventSource('/api/v1/jobs/{job_id}/events')`, and should fall back to polling `GET /jobs/{job_id}` if the stream breaks.

---

### 4.1c Hardware Effort Levels

Users choose how much of the machine an ingestion job may use. Each level is a predefined share of the server's CPU threads, split between the engines. Speech recognition runs alongside the other stages, so it gets 40 % of the budget. Segmentation, embedding and OCR run one after another and share the rest.

| Level | CPU threads used | e.g. 12 threads: total / OCR / speech / embedding / video |
|---|---|---|
| `low` | 25 % | 3 / 2 / 1 / 2 / 2 |
| `balanced` (default, `HARDWARE_EFFORT`) | 50 % | 6 / 4 / 2 / 4 / 4 |
| `high` | 75 % | 9 / 5 / 4 / 5 / 5 |
| `max` | 100 % | 12 / 7 / 5 / 7 / 7 |

- **Choose it**: `effort` form field on `POST /videos/upload`, or `"effort"` in the `POST /videos/{id}/reprocess` body. Leave it out to use the server default. Unknown values return `422`.
- **List the levels**: `GET /system/hardware` returns `cpu_count`, `default_effort` and, for each level, its `label`, `description`, `cpu_share` and `cpu_threads` on this machine.
- **Job status**: `GET /jobs/{id}` (and the event stream) include `effort` and `cpu_threads`.
- **Where the limits apply**:
  - PaddleOCR and faster-whisper `cpu_threads` are fixed when the model is created, so the first job at a different level reloads that model once. PP-StructureV3 takes about 50 s to load on CPU.
  - PyTorch (SigLIP2) and OpenCV limits are process-wide and set when a job starts; when jobs overlap, the latest job's level wins.
  - ffmpeg keyframe extraction gets `-threads`.
  - GPU work is not limited by the levels (`OCR_DEVICE` / `ASR_DEVICE` choose the device).

### 4.2 Reprocess Video

Trigger deep multimodal processing (extracting fine-grained figures, detailed diagrams, high-resolution embeddings) on a video originally indexed under `basic` mode.

- **Method**: `POST`
- **Path**: `/videos/{video_id}/reprocess`
- **Content-Type**: `application/json`

#### Request Body
```json
{
  "mode": "deep"
}
```

#### Response (`202 Accepted`)
```json
{
  "video_id": "vid_9f8a2c1b",
  "job_id": "job_b4c911a2",
  "status": "queued",
  "message": "Deep reprocessing job enqueued."
}
```

---

## 5. Search & Navigation Engine

### 5.1 Execute Search Query

Query a single video or an entire corpus using natural language. Resolves speech cues, visual figures, slide text, compound requirements, and temporal constraints.

- **Method**: `POST`
- **Path**: `/search`
- **Content-Type**: `application/json`

#### Request Body
```json
{
  "query": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers, compared with 6 other models?",
  "target": {
    "type": "video",
    "id": "vid_9f8a2c1b"
  },
  "max_results": 5,
  "min_confidence": 0.40,
  "enable_vlm_verification": true
}
```

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `query` | String | Yes | Natural-language prompt from the user. |
| `target.type` | String | Yes | Target search scope: `"video"` or `"corpus"`. |
| `target.id` | String | Yes | The ID of the target video or corpus. |
| `max_results` | Integer | No | Max number of hits to return (default: `5`, max: `20`). |
| `min_confidence` | Float | No | Minimum confidence threshold from `0.0` to `1.0` (default: `0.40`). |
| `enable_vlm_verification`| Boolean | No | Run VLM verification re-ranker on top candidates (default: `true`). |

---

#### Response (`200 OK` - Matches Found)
```json
{
  "query": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers, compared with 6 other models?",
  "parsed_schema": {
    "raw_prompt": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers, compared with 6 other models?",
    "topic": "VGG model comparison",
    "on_screen_text": "19 layers",
    "figure_type": "chart",
    "visual_attrs": {
      "shapes": ["bar graph"],
      "colors": []
    },
    "temporal": null
  },
  "results_count": 2,
  "hits": [
    {
      "hit_rank": 1,
      "video_id": "vid_9f8a2c1b",
      "video_title": "Stanford CS231n - Lecture 9 CNN Architectures",
      "segment_id": "seg_012",
      "timestamp": 774.0,
      "end_timestamp": 820.0,
      "confidence": 0.94,
      "reason": "Matched bar chart labeled with ILSVRC winners comparing 7 models, with explicit on-screen text '19 layers' for VGG.",
      "matched_modalities": ["visual", "ocr"],
      "keyframe_thumbnail_url": "/api/v1/media/keyframes/vid_9f8a2c1b/seg_012.jpg",
      "slide_snippet": "ILSVRC 2014 Winners: VGG (19 layers) Top-5 error...",
      "speech_snippet": "If we look at this comparison across the 7 models, VGG with 19 layers performs..."
    },
    {
      "hit_rank": 2,
      "video_id": "vid_9f8a2c1b",
      "video_title": "Stanford CS231n - Lecture 9 CNN Architectures",
      "segment_id": "seg_015",
      "timestamp": 930.0,
      "end_timestamp": 955.0,
      "confidence": 0.81,
      "reason": "Recap slide showing the same comparative bar graph during architectural trade-off discussion.",
      "matched_modalities": ["visual"],
      "keyframe_thumbnail_url": "/api/v1/media/keyframes/vid_9f8a2c1b/seg_015.jpg",
      "slide_snippet": "ILSVRC 2014 Winners (Revisited)",
      "speech_snippet": "Remember back here when we looked at the 19-layer architecture..."
    }
  ]
}
```

---

#### Response (`200 OK` - Out of Corpus / No Confidence Match)
When a prompt refers to content not present in the video, or confidence falls below `min_confidence`:
```json
{
  "query": "At which moment did the professor discuss quantum annealing algorithms?",
  "parsed_schema": {
    "raw_prompt": "At which moment did the professor discuss quantum annealing algorithms?",
    "topic": "quantum annealing algorithms",
    "on_screen_text": null,
    "figure_type": null,
    "visual_attrs": {},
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
  - `Range: bytes={start}-{end}` (e.g., `bytes=0-1048575` or `bytes=15728640-`)

#### Response (`206 Partial Content`)
- **Headers**:
  - `Content-Range: bytes 0-1048575/524288000`
  - `Accept-Ranges: bytes`
  - `Content-Length: 1048576`
  - `Content-Type: video/mp4`
- **Body**: Binary video chunk.

---

### 6.2 Get Keyframe Thumbnail

Retrieve high-resolution slide keyframe thumbnail images for display on search hit cards and scrubbing previews.

- **Method**: `GET`
- **Path**: `/media/keyframes/{video_id}/{segment_id}.jpg`

#### Response (`200 OK`)
- **Headers**:
  - `Content-Type: image/jpeg`
  - `Cache-Control: public, max-age=86400`
- **Body**: Binary JPEG image.

---

## 7. Error Handling & Standard Error Codes

When a non-2xx status code is returned, the JSON body contains a descriptive error payload:

```json
{
  "detail": {
    "code": "ERROR_CODE_STRING",
    "message": "Human readable explanation of the failure."
  }
}
```

### Common HTTP Error Codes

| HTTP Status | Error Code (`detail.code`) | Description |
| :--- | :--- | :--- |
| `400 Bad Request` | `VIDEO_UNSUPPORTED_FORMAT` | Uploaded file extension or MIME type is not allowed. |
| `400 Bad Request` | `INVALID_SEARCH_TARGET` | Target type is not `"video"` or `"corpus"`. |
| `404 Not Found` | `VIDEO_NOT_FOUND` | Specified `video_id` does not exist. |
| `404 Not Found` | `JOB_NOT_FOUND` | Specified `job_id` does not exist. |
| `404 Not Found` | `KEYFRAME_NOT_FOUND` | Keyframe image does not exist for the given segment. |
| `409 Conflict` | `VIDEO_ALREADY_PROCESSING` | A reprocessing job is already running for this video. |
| `422 Unprocessable` | `VALIDATION_ERROR` | Request payload fails Pydantic schema validation. |
| `500 Internal Error` | `PROCESSING_PIPELINE_ERROR`| Unhandled internal exception occurred in backend pipeline. |

#### Example 422 Validation Error
```json
{
  "detail": [
    {
      "loc": ["body", "min_confidence"],
      "msg": "ensure this value is less than or equal to 1.0",
      "type": "value_error.number.not_le"
    }
  ]
}
```
