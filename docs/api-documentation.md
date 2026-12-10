# API Documentation: Prompt-Guided Lecture Video Navigation

> **Base URL**: `/api/v1`  
> **Backend Framework**: FastAPI (Python)  
> **Frontend Framework**: React (TypeScript / JavaScript)  
> **Specification Version**: `1.0.0`  
> **Data Format**: JSON (`application/json`) / Multipart Form (`multipart/form-data`)

---

## Table of Contents

1. [Overview & Standards](#1-overview--standards)
2. [Authentication & User Management](#2a-authentication--user-management)
3. [Data Models & Types](#2-data-models--types)
3. [Video & Corpus Management](#3-video--corpus-management)
   - [Upload Video](#31-upload-video)
   - [List Videos](#32-list-videos)
   - [Get Video Details](#33-get-video-details)
   - [Delete Video](#34-delete-video)
   - [Create Corpus](#35-create-corpus)
   - [List Corpora](#36-list-corpora)
   - [Update, Delete & Merge Corpora](#36a-update-delete--merge-corpora)
   - [Rename or Move Videos](#36b-rename-or-move-videos)
   - [Video Metadata Endpoints](#37-video-metadata-endpoints)
4. [Asynchronous Job Orchestration](#4-asynchronous-job-orchestration)
   - [Get Job Status](#41-get-job-status)
   - [Progressive Indexing](#41a-progressive-indexing-per-stage-progress--partial-search)
   - [Stream Job Progress (SSE)](#41b-stream-job-progress-server-sent-events)
   - [Hardware Effort Levels](#41c-hardware-effort-levels)
   - [Server Pipeline & Storage](#41d-server-pipeline--storage)
   - [Reprocess Video](#42-reprocess-video)
   - [Reindex Video](#43-reindex-video)
5. [Search & Navigation Engine](#5-search--navigation-engine)
   - [Execute Search Query](#51-execute-search-query)
5a. [Notebooks & Study Notes](#5a-notebooks--study-notes)
5b. [Lecture Outline](#5b-lecture-outline)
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
- **Auth & CORS**: Cookie-backed password authentication (`lecture_nav_session` `HttpOnly` cookie, `SameSite=Lax`, `Path=/api`) with SQLite-backed server sessions, per-user workspace isolation, and an `admin` role. All workspace endpoints (`videos`, `corpora`, `jobs`, `search`, `media`, `metadata`, `notebooks`, `system`) require an authenticated session (`401 UNAUTHENTICATED` otherwise); only `/`, `/api/v1/health`, and `/api/v1/auth/{config,login,register,logout}` are public. Browser origins allowed by CORS come from `CORS_ORIGINS`; admin/dev-only endpoints additionally require `ENABLE_ADMIN_ENDPOINTS=1`.

---

## 2a. Authentication & User Management

All `/auth/*` and `/users/*` routes operate over standard JSON and set/read the `lecture_nav_session` cookie.

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/auth/config` | Public | Returns `{ allow_registration, allow_user_uploads }`. |
| `POST` | `/auth/login` | Public | Verifies `{ identifier, password, remember_session }`, sets `lecture_nav_session` cookie, returns `UserResponse`. |
| `POST` | `/auth/register` | Public (`ALLOW_REGISTRATION=1`) | Creates a `user` account (`409 USERNAME_TAKEN`), sets session cookie, returns `201 UserResponse`. |
| `POST` | `/auth/logout` | Public | Deletes server session and clears cookie (`204`). |
| `GET` | `/auth/me` | Required (`401`) | Returns the current `UserResponse`. |
| `POST` | `/auth/change-password` | Required (`401`) | Verifies `current_password`, updates password (`new_password`), revokes all other sessions (`204`). |
| `GET` | `/users` | Admin (`403`) | Lists all user accounts and their owned video counts. |
| `POST` | `/users` | Admin (`403`) | Creates a `user` or `admin` account (`201`). |
| `PATCH` | `/users/{user_id}` | Admin (`403`) | Updates `display_name`, `role`, `is_active`, or `new_password`; disabling/resetting revokes active sessions. |
| `DELETE` | `/users/{user_id}` | Admin (`403`) | Deletes a user account (cannot delete self; owned videos/corpora set `owner_id=null`). |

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
How much CPU the job may use is set with the optional `effort` field (§4.1c).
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
- `400 VIDEO_UNREADABLE` — with a real segmenter (`USE_REAL_SEGMENTER=1`), the file cannot be decoded as a video.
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

### 3.6a Update, Delete & Merge Corpora

Folder management in the UI's *Manage Corpus* drawer is stored through these endpoints.

| Method & Path | Body | Response | Notes |
| :--- | :--- | :--- | :--- |
| `PATCH /corpora/{corpus_id}` | `{"name"?: string, "description"?: string \| null}` | `200` corpus | Omitted fields stay unchanged. Names are trimmed; blank names are `422`. |
| `DELETE /corpora/{corpus_id}` | — | `204` | The corpus's videos are **kept** and become uncategorized (`corpus_id: null`). |
| `POST /corpora/{corpus_id}/merge` | `{"target_corpus_id": string}` | `200` target corpus | Moves every video into the target, then deletes the source. Merging into itself is `400 CORPUS_MERGE_SELF`. |

All three return `404 CORPUS_NOT_FOUND` for an unknown corpus (or merge target).

### 3.6b Rename or Move Videos

| Method & Path | Body | Response | Notes |
| :--- | :--- | :--- | :--- |
| `PATCH /videos/{video_id}` | `{"title"?: string, "corpus_id"?: string \| null}` | `200` video list item (§3.2) | `corpus_id: null` moves the video out of its corpus; omitted fields stay unchanged. |
| `POST /videos/move` | `{"video_ids": string[], "corpus_id": string \| null}` | `200 {"corpus_id", "moved", "not_found": string[]}` | Bulk move (1–500 ids). Unknown video ids are listed in `not_found`, not an error. |

`404 VIDEO_NOT_FOUND` / `404 CORPUS_NOT_FOUND` for an unknown video or target corpus.

---

### 3.7 Video Metadata Endpoints

All four live under `/videos/{video_id}/metadata` and return `404 VIDEO_NOT_FOUND` for an unknown video.

| Method & Path | Purpose | Response |
| :--- | :--- | :--- |
| `GET /videos/{video_id}/metadata` | Full technical metadata: stream info plus, per segment, OCR blocks (bboxes, formulas), figures, ASR words with timestamps. | `200` `VideoMetadataDetail` |
| `POST /videos/{video_id}/metadata/extract` | Re-read stream metadata (duration, fps, resolution, frame count, file size) from the stored file with OpenCV and save it. | `200` `VideoStreamMetadata`; `404 FILE_NOT_FOUND` if the file is missing |
| `GET /videos/{video_id}/metadata/export` | Export the canonical `metadata.json` (schema `1.0.0`: segments with `start`, `end`, `keyframe`, `keyframe_hash`, `ocr`, `figures`, `asr_transcript`, `asr_words`). Also written to `METADATA_DIR/<video_id>.json` after each ingestion. | `200` `CanonicalVideoMetadata` |
| `POST /videos/{video_id}/metadata/import` | **Admin/dev only.** Replace the video's segments with a canonical `metadata.json` body and rebuild its indices, bypassing ingestion. | `200` `{status, video_id, slide_count, duration, warning, message}`; `403 ADMIN_ENDPOINTS_DISABLED` unless `ENABLE_ADMIN_ENDPOINTS=1`; `409 JOB_IN_PROGRESS` while a job runs |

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

The server runs `INGESTION_MAX_CONCURRENT_JOBS` jobs at a time (default 1). Later jobs stay `queued`
with `detail_message` "Waiting for another lecture to finish indexing." until a slot is free.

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

### 4.1c Hardware Effort Levels (Admin-Only Control)

Administrators can choose how much of the machine an ingestion job may use. Regular `user` accounts always run with the server default (`HARDWARE_EFFORT`) and receive `403 ADMIN_REQUIRED` if they request `GET /system/hardware` or pass a non-null `effort`. Each level is a predefined share of the server's CPU threads, split between the engines. Speech recognition runs alongside the other stages, so it gets 40 % of the budget. Segmentation, embedding and OCR run one after another and share the rest.

| Level | CPU threads used | e.g. 12 threads: total / OCR / speech / embedding / video |
|---|---|---|
| `low` | 25 % | 3 / 2 / 1 / 2 / 2 |
| `balanced` (default, `HARDWARE_EFFORT`) | 50 % | 6 / 4 / 2 / 4 / 4 |
| `high` | 75 % | 9 / 5 / 4 / 5 / 5 |
| `max` | 100 % | 12 / 7 / 5 / 7 / 7 |

- **Choose it (admin-only)**: `effort` form field on `POST /videos/upload`, or `"effort"` in the `POST /videos/{id}/reprocess` body. Leave it out to use the server default. Non-admin overrides return `403 ADMIN_REQUIRED`; unknown values return `422`.
- **List the levels (admin-only)**: `GET /system/hardware` returns `cpu_count`, `default_effort` and, for each level, its `label`, `description`, `cpu_share` and `cpu_threads` on this machine (`403 ADMIN_REQUIRED` for regular users).
- **Job status**: `GET /jobs/{id}` (and the event stream) include `effort` and `cpu_threads`.
- **Where the limits apply**:
  - PaddleOCR and faster-whisper `cpu_threads` are fixed when the model is created, so the first job at a different level reloads that model once. PP-StructureV3 takes about 50 s to load on CPU.
  - PyTorch (SigLIP2) and OpenCV limits are process-wide and set when a job starts; when jobs overlap, the latest job's level wins.
  - ffmpeg keyframe extraction gets `-threads`.
  - GPU work is not limited by the levels (`OCR_DEVICE` / `ASR_DEVICE` choose the device).

### 4.1d Server Pipeline & Storage

- **Method**: `GET`
- **Path**: `/system/info`

What the server runs and holds; the UI's *Settings* modal, upload limit text and sidebar storage bar
read it. `pipeline` is read from the live pipeline instances, so `real: false` means that stage runs
the lightweight mock engine (`USE_REAL_*=0`). `ai_providers` lists the choices for the search
field `ai_provider`, each `{id, label, available, model, unavailable_reason}`.

```json
{
  "cpu_count": 12,
  "default_effort": "balanced",
  "max_upload_bytes": 1073741824,
  "allowed_extensions": [".mp4", ".mkv", ".mov", ".webm"],
  "pipeline": [
    {"stage": "segmenter", "label": "Slide segmentation", "engine": "PySceneDetect", "real": true, "detail": "threshold 8.0"},
    {"stage": "asr", "label": "Speech recognition", "engine": "faster-whisper", "real": true, "detail": "model small, device cuda"},
    {"stage": "ocr", "label": "Slide text & formulas", "engine": "Mock (demo data)", "real": false, "detail": "Set USE_REAL_* = 1 on the server for real processing."}
  ],
  "storage": {"videos": 14, "used_bytes": 5368709120, "disk_free_bytes": 107374182400, "disk_total_bytes": 536870912000}
}
```

`pipeline[].stage` is one of `segmenter`, `asr`, `ocr`, `figures`, `embedder`, `verifier`.
`storage.used_bytes` counts uploads, keyframes and indices.

---

### 4.2 Reprocess Video

Re-run the **whole** ingestion pipeline (segmentation, ASR, OCR, figures, embeddings) on the stored
video file, optionally at another hardware effort level (§4.1c). Use it to retry a video that failed
or was indexed with errors (`completed_with_errors`), or to re-index at a higher effort. The video
goes back to `processing` and stays searchable with its previous index until the new slides are
segmented; then the old segments are replaced and it becomes searchable again stage by stage
(progressive indexing, §4.1a).

- **Method**: `POST`
- **Path**: `/videos/{video_id}/reprocess`
- **Content-Type**: `application/json`

#### Request Body
```json
{
  "effort": "high"
}
```

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `effort` | String | No | `low`, `balanced`, `high` or `max` (admin-only). Omitted: the server default (`HARDWARE_EFFORT`). |

#### Response (`202 Accepted`)
```json
{
  "video_id": "vid_9f8a2c1b",
  "job_id": "job_b4c911a2",
  "status": "queued",
  "message": "Reprocessing job enqueued.",
  "effort": "high"
}
```

Follow the job with `GET /jobs/{job_id}` or the event stream (§4.1b).

| Error | When |
| :--- | :--- |
| `403 ADMIN_REQUIRED` | Non-admin user supplied a custom `effort`. |
| `404 VIDEO_NOT_FOUND` | Unknown video. |
| `409 JOB_IN_PROGRESS` | The video already has a queued or running job. |
| `422` | Unknown `effort` value. |

---

### 4.3 Reindex Video

Re-embed a video's stored segment text (and keyframes) with the current embedder and rebuild its
FAISS and BM25 indices, **without** re-running segmentation, ASR or OCR (e.g. to migrate old 384-d
indices to SigLIP2 768-d). It is fast and synchronous; use `POST /videos/{video_id}/reprocess` (§4.2)
to re-run the whole pipeline instead. `backend/scripts/reindex.py` does the same for every video.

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

`404 VIDEO_NOT_FOUND` for an unknown video. `409 JOB_IN_PROGRESS` while the video has a queued or
running job (the job rebuilds the index itself). `409 REINDEX_IN_PROGRESS` while another reindex of the
same video is running. The re-embedding runs in a worker thread, so other requests are served meanwhile.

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
| `enable_vlm_verification`| Boolean | No | Verify ranked candidates with the AI verifier (default: `true`). |
| `ai_provider` | String | No | `"gemini"`, `"claude"` or `"none"` (local text check, nothing sent to a cloud model). Omitted: the server's configured verifier. Cloud models need `USE_REAL_VERIFIER=1`. A failed Claude check falls back to the local one and adds a `warnings` entry. |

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

## 5a. Notebooks & Study Notes

A notebook collects moments from search results or lecture outlines. The server can turn
them into an AI-written Markdown study note. Notebook ids start with `nb_`, item ids with `nbi_`.

| Method | Path | Body | Response |
| :--- | :--- | :--- | :--- |
| `POST` | `/notebooks` | `{"name", "description"?}` | `201` notebook |
| `GET` | `/notebooks` | | `{"total", "items": [notebook]}`, oldest first |
| `GET` | `/notebooks/{notebook_id}` | | notebook + `"items": [moment]` (order added) |
| `PATCH` | `/notebooks/{notebook_id}` | `{"name"?, "description"?}` | notebook |
| `DELETE` | `/notebooks/{notebook_id}` | | `204`; deletes its moments and note, never videos |
| `POST` | `/notebooks/{notebook_id}/items` | see below | `201` moment |
| `DELETE` | `/notebooks/{notebook_id}/items/{item_id}` | | `204` |
| `POST` | `/notebooks/{notebook_id}/study-note` | | study note (generates and stores it, replacing the previous one); optional query `ai_provider=gemini\|claude\|none` |
| `GET` | `/notebooks/{notebook_id}/study-note` | | the stored study note |

**Notebook**: `notebook_id`, `name`, `description`, `item_count`, `created_at`, `updated_at`,
`study_note` (`null`, or `{"engine", "ai_generated", "generated_at", "item_count"}`).

**Add a moment**: the fields of a `SearchHit` (5.1), plus the query that found it:
```json
{
  "video_id": "vid_9f8a2c1b",
  "segment_id": "seg_004",
  "timestamp": 360.0,
  "end_timestamp": 540.0,
  "query": "VGG convolutional filters",
  "reason": "Gemini: the slide compares VGG-16 and VGG-19.",
  "slide_snippet": "VGGNet Comparison: 16 and 19 layers",
  "speech_snippet": "Now looking at VGG..."
}
```
The moment response adds `item_id`, `notebook_id`, `video_title`, `keyframe_thumbnail_url` and `added_at`.
A moment is tied to its video: deleting the video removes it from every notebook. After a
reprocess (new segment ids) the moment is matched to the segment covering its time range.

**Study note** (`POST`): the server sends each moment's slide text (OCR), lecturer speech (ASR),
figure descriptions and up to `STUDY_NOTE_MAX_IMAGES` slide keyframes to Gemini (the
`GEMINI_MODELS` ladder; **one request per call**, more only when a model fails) and stores the
Markdown answer. Without a Gemini key, or when every model fails, it stores a model-free outline
of the moments instead and says why:
```json
{
  "notebook_id": "nb_1a2b3c4d",
  "notebook_name": "Midterm review - CNNs",
  "markdown": "# Convolutional networks
...",
  "engine": "gemini-3.5-flash-lite",
  "ai_generated": true,
  "generated_at": "2026-12-02T03:15:47",
  "item_count": 2,
  "warning": null
}
```
The UI renders `markdown` and offers it as a `.md` download.

---

## 5b. Lecture Outline

The outline is computed on demand from saved slide text and timed speech. It is
cached per video and preprocessing revision in SQLite.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/videos/{video_id}/outline` | Read cached chapters or current progress. |
| `POST` | `/videos/{video_id}/outline` | Queue an outline if the video is ready. Returns `202` and the current state. |
| `PATCH` | `/videos/{video_id}/outline` | Save edits with `{"version": 1, "chapters": [{"title": "...", "start": 0}]}`. |

The state includes `status` (`idle`, `waiting`, `queued`, `running`, `ready`,
`unavailable`, or `failed`), `progress` (0–100), `message`, `sources`,
`version`, and `chapters`. Chapter ranges are in seconds and cover the
video from zero to its duration. Moments have `time`, `text`, `source`
(`slide` or `speech`), and optional `segment_id` and `end_time`. Clients
can send a selected moment to the existing Notebook items endpoint.
Edits with an outdated version return `409 OUTLINE_CHANGED`. Invalid chapter
boundaries return `422 INVALID_CHAPTER_TIMES`.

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

Serves the segment's stored keyframe file (e.g. `KEYFRAMES_DIR/vid_9f8a2c1b/job_4c2e91aa/seg_003.jpg`), falling back
to `KEYFRAMES_DIR/{video_id}/{segment_id}.jpg`. Only files inside `KEYFRAMES_DIR` are served.

#### Response (`200 OK`)
- **Headers**:
  - `Content-Type: image/jpeg`
  - `Cache-Control: private, max-age=86400`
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
| `400 Bad Request` | `VIDEO_UNREADABLE` | Upload OpenCV cannot decode (corrupt file, unsupported codec), when a real segmenter is configured (`USE_REAL_SEGMENTER=1`; the mock segmenter accepts any bytes). |
| `400 Bad Request` | `INVALID_CURRENT_PASSWORD` | `POST /auth/change-password` with wrong current password. |
| `400 Bad Request` | `CANNOT_DISABLE_SELF` / `CANNOT_DEMOTE_SELF` / `CANNOT_DELETE_SELF` | Admin self-lockout protection on `/users/{id}`. |
| `401 Unauthorized` | `UNAUTHENTICATED` / `INVALID_CREDENTIALS` | Missing/expired session cookie or invalid login password. |
| `403 Forbidden` | `FORBIDDEN` / `ADMIN_REQUIRED` / `REGISTRATION_DISABLED` / `UPLOADS_RESTRICTED` / `ACCOUNT_DISABLED` | Permission, role, or policy check failed. |
| `403 Forbidden` | `ADMIN_ENDPOINTS_DISABLED` | `POST /videos/{id}/metadata/import` while `ENABLE_ADMIN_ENDPOINTS` is not `1`. |
| `404 Not Found` | `USER_NOT_FOUND` | Unknown `user_id` on `/users/{id}`. |
| `409 Conflict` | `USERNAME_TAKEN` | Duplicate username during registration or admin user creation. |
| `429 Too Many Requests` | `TOO_MANY_ATTEMPTS` | More than 10 failed login attempts from the same IP/username within 60 seconds. |
| `404 Not Found` | `VIDEO_NOT_FOUND` | Unknown `video_id` (video, metadata, reindex, delete, stream routes). |
| `404 Not Found` | `CORPUS_NOT_FOUND` | Upload with an unknown `corpus_id`. |
| `404 Not Found` | `JOB_NOT_FOUND` | Unknown `job_id`. |
| `404 Not Found` | `FILE_NOT_FOUND` | The video's file is missing on disk (stream, metadata extract). |
| `404 Not Found` | `KEYFRAME_NOT_FOUND` | No keyframe image for the given segment. |
| `400 Bad Request` | `NOTEBOOK_EMPTY` | Study note requested for a notebook without moments. |
| `404 Not Found` | `NOTEBOOK_NOT_FOUND` | Unknown `notebook_id`. |
| `404 Not Found` | `NOTEBOOK_ITEM_NOT_FOUND` | Unknown `item_id` in that notebook. |
| `404 Not Found` | `SEGMENT_NOT_FOUND` | Adding a moment whose `segment_id` is not in the video. |
| `404 Not Found` | `STUDY_NOTE_NOT_FOUND` | `GET` study note before one was created. |
| `409 Conflict` | `NOTEBOOK_ITEM_EXISTS` | That moment is already in the notebook. |
| `409 Conflict` | `STUDY_NOTE_IN_PROGRESS` | A study note for that notebook is already being generated. |
| `409 Conflict` | `JOB_IN_PROGRESS` | Reprocess, reindex or metadata import while the video has a queued or running job. |
| `409 Conflict` | `REINDEX_IN_PROGRESS` | Reindex while another reindex of the same video is running. |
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
