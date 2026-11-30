# API Design Between Frontend (React) and Backend (FastAPI)

## Status

Accepted (amended 2026-11-25: single ingestion pipeline, no basic/deep modes; amended 2026-11-28: `/reprocess` re-runs the whole pipeline at a chosen hardware effort level, `/reindex` only re-embeds; multi-video search target; metadata endpoints; upload limits and implemented error codes. `docs/api-documentation.md` is the full reference.)

## Context

Our application ("Prompt-Guided Navigation in Lecture Videos") requires smooth communication between the React frontend and FastAPI backend. The system needs to support:
1. Video and corpus ingestion (uploading single videos or referencing batch folders).
2. Asynchronous offline processing (frame sampling, slide segmentation, ASR transcription, OCR extraction, figure detection, and vector/lexical indexing).
3. Status polling / real-time progress updates so the frontend can notify users of ingestion stages and errors.
4. Fast online query resolution (parsing natural-language prompts, candidate filtering, scoring, deduplication, and optional VLM verification).
5. Video asset and keyframe serving (retrieving video streams, keyframe preview thumbnails, and timestamp metadata).

We need an agreed-upon, robust API contract that adheres to RESTful best practices, leverages FastAPI's native Pydantic schema validation, and enables clear separation of concerns between client and server.

### Computational Thinking Analysis

1. **Decomposition**:
   Break down the communication requirements into distinct functional domains:
   - **Video/Corpus Management (`/api/v1/videos`, `/api/v1/corpora`)**: Uploading files, listing processed videos, inspecting metadata, and managing lecture collections.
   - **Task/Job Orchestration (`/api/v1/jobs`)**: Tracking asynchronous video preprocessing jobs (one ingestion pipeline) without blocking HTTP requests.
   - **Search & Retrieval (`/api/v1/search`)**: Executing prompt queries against indexed videos or collections, returning ranked timestamps, matched modalities, and confidence scores.
   - **Media Streaming & Assets (`/api/v1/media`)**: Streaming video segments and serving keyframe/figure thumbnail images for UI display.

2. **Pattern Recognition**:
   - Long-running pipelines (like video segmentation, ASR, and OCR) cannot complete within a standard synchronous HTTP request timeout (~30s). We recognize the **Asynchronous Job / Polling pattern**: `POST /videos/upload` returns `202 Accepted` with a `job_id`, and `GET /jobs/{job_id}` returns progress metrics until `status: "completed"`.
   - Search results follow a standard **Ranked Hit List pattern** common to search engines: total candidates, query decomposition breakdown (for user transparency/debugging), and an ordered array of timestamp hits with explanations.
   - Media streaming follows the **HTTP Byte-Range pattern** (`Range: bytes=...`, `206 Partial Content`) natively handled by FastAPI/Starlette to enable instant video scrubbing.

3. **Abstraction**:
   - The frontend does not need to know internal ML pipeline specifics (e.g., whether faster-whisper or PP-StructureV3 is running; whether FAISS or Qdrant stores the vectors).
   - The API abstracts these internals into unified, strongly typed payloads: `Segment`, `SearchResult`, `VideoMetadata`, and `JobStatus`.

4. **Algorithm Design (Interaction Recipe)**:
   - *Ingestion Flow*:
     1. User uploads a video through React $\rightarrow$ `POST /api/v1/videos/upload` (multipart/form-data: file, optional title and corpus).
     2. FastAPI saves the file, enqueues background processing, and returns `{ video_id, job_id, status: "queued" }` with HTTP `202`.
     3. React polls `GET /api/v1/jobs/{job_id}` at dynamic intervals (e.g., every 2s) displaying stage progress (`segmenting`, `transcribing`, `ocr`, `indexing`) and `progress_percent`; after a reload it resumes from `latest_job` in `GET /api/v1/videos`.
     4. When job status reaches `completed`, the video enters `ready` state.
   - *Search Flow*:
     1. User submits a query (e.g., *"bar graph of VGG-19 compared with 6 other models"*) against the videos the user checked (`target.type: "videos"`), one video, or a corpus.
     2. React issues `POST /api/v1/search`.
     3. FastAPI parses the query, retrieves lexical + dense candidates, applies the temporal constraint, fuses and gates scores, optionally verifies candidates, and returns ranked results with timestamps, thumbnails, and reasoning.
     4. User clicks a result card $\rightarrow$ React player seeks to `timestamp` using the media stream URL (`/api/v1/media/videos/{video_id}`).

---

## Decision

We define a standardized RESTful API under the `/api/v1` namespace using JSON payloads for data exchange and standard HTTP status codes.

### 1. Data Schemas (Pydantic / TypeScript Aligned)

```typescript
// Shared Types
type FigureType = "chart" | "diagram" | "image" | "table" | "equation" | "code";
type JobStage = "queued" | "segmenting" | "transcribing" | "ocr" | "figure_detection" | "indexing" | "completed" | "failed";

// Parsed Prompt Schema (Exposed for search inspection)
interface QuerySchema {
  raw_prompt: string;
  topic?: string;
  on_screen_text?: string;
  figure_type?: FigureType;
  temporal?: "first half" | "second half";  // enforced: keeps segments in that half of the video
}

// Search target
type SearchTarget =
  | { type: "video"; id: string }
  | { type: "videos"; ids: string[] }   // several videos ranked together (the UI's checked videos)
  | { type: "corpus"; id: string };

// Search Result Item
interface SearchHit {
  hit_rank: number;
  video_id: string;
  video_title: string;
  segment_id: string;
  timestamp: number;          // In seconds (start time of slide/segment)
  end_timestamp: number;      // In seconds
  confidence: number;         // 0.0 to 1.0
  reason: string;             // Human-readable explanation of why this moment was matched
  matched_modalities: ("ocr" | "asr" | "visual")[];
  keyframe_thumbnail_url: string;
  slide_snippet?: string;     // Matched OCR text snippet
  speech_snippet?: string;    // Matched ASR transcript snippet
}

// Background Job Status
interface JobStatusResponse {
  job_id: string;
  video_id: string;
  status: JobStage;
  progress_percent: number;   // 0 to 100
  detail_message?: string;
  error?: string;
}
```

---

### 2. Endpoints Specification

#### 2.1 Video & Corpus Management

* `POST /api/v1/videos/upload`
  - **Purpose**: Upload a new lecture video for indexing.
  - **Content-Type**: `multipart/form-data`
  - **Form Parameters**:
    - `file`: Video binary (`mp4`, `mkv`, `mov`, `webm`; else `400 VIDEO_UNSUPPORTED_FORMAT`), at most `MAX_UPLOAD_BYTES` (default 1 GiB, matching nginx; else `413 VIDEO_TOO_LARGE`).
    - `title` (optional): User-friendly title.
    - `corpus_id` (optional): Assign video to an existing corpus.
  - **Response (`202 Accepted`)**:
    ```json
    {
      "video_id": "vid_9f8a2c1b",
      "title": "Stanford CS231n - Lecture 9",
      "job_id": "job_e7d23a10",
      "status": "queued",
      "message": "Video uploaded successfully. Preprocessing initiated."
    }
    ```

* `GET /api/v1/videos`
  - **Purpose**: List all indexed or uploaded videos.
  - **Query Params**: `corpus_id` (optional), `status` (optional: `ready`, `processing`, `failed`), `limit`, `offset`.
  - **Response (`200 OK`)**:
    ```json
    {
      "items": [
        {
          "video_id": "vid_9f8a2c1b",
          "title": "Stanford CS231n - Lecture 9",
          "duration": 4820.5,
          "status": "ready",
          "slide_count": 52,
          "created_at": "2026-10-31T14:00:00Z",
          "latest_job": { "job_id": "job_e7d23a10", "status": "completed", "progress_percent": 100 }
        }
      ],
      "total": 1
    }
    ```

* `GET /api/v1/videos/{video_id}`
  - **Purpose**: Get detailed metadata of a specific video (duration, resolution, slide count, segments breakdown).
  - **Response (`200 OK`)**

* `DELETE /api/v1/videos/{video_id}`
  - **Purpose**: Delete a video and remove its associated index entries, keyframes, and media.
  - **Response (`204 No Content`)**

* `POST /api/v1/corpora` & `GET /api/v1/corpora`
  - **Purpose**: Create and organize folders/collections of lecture videos (e.g., "Machine Learning Course").

* Video metadata (`GET /api/v1/videos/{video_id}/metadata`, `POST …/metadata/extract`, `GET …/metadata/export`, `POST …/metadata/import`)
  - **Purpose**: Detailed per-segment metadata, re-reading stream metadata, and exporting/importing the canonical `metadata.json`. Import is admin/dev only (`403 ADMIN_ENDPOINTS_DISABLED` unless `ENABLE_ADMIN_ENDPOINTS=1`).

---

#### 2.2 Asynchronous Job Orchestration

* `GET /api/v1/jobs/{job_id}`
  - **Purpose**: Poll the progress of an offline preprocessing task.
  - **Response (`200 OK`)**:
    ```json
    {
      "job_id": "job_e7d23a10",
      "video_id": "vid_9f8a2c1b",
      "status": "transcribing",
      "progress_percent": 45,
      "detail_message": "Running speech-to-text alignment (Segment 23/52)...",
      "error": null
    }
    ```

* `POST /api/v1/videos/{video_id}/reprocess`
  - **Purpose**: Re-run the whole ingestion pipeline on the stored file (retry a failed or partial video, or re-index at another hardware effort level).
  - **Request**: `{ "effort": "low" | "balanced" | "high" | "max" }` (optional).
  - **Response (`202 Accepted`)**: `{ video_id, job_id, status, message, effort }`; `409 JOB_IN_PROGRESS` while a job runs.

* `POST /api/v1/videos/{video_id}/reindex`
  - **Purpose**: Re-embed the stored segments with the current embedder and rebuild the video's FAISS/BM25 indices (no re-segmentation/ASR/OCR).
  - **Response (`200 OK`)**: `{ video_id, segments_indexed, previous_embedding_dim, embedding_dim }`.
  - Fast and synchronous; use `/reprocess` to re-run segmentation, ASR and OCR.

---

#### 2.3 Search & Navigation

* `POST /api/v1/search`
  - **Purpose**: Execute a natural-language navigation search over one video, several videos, or a corpus.
  - **Request Body**:
    ```json
    {
      "query": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers?",
      "target": {
        "type": "videos",
        "ids": ["vid_9f8a2c1b", "vid_1a2b3c4d"]
      },
      "max_results": 5,
      "min_confidence": 0.4,
      "enable_vlm_verification": true
    }
    ```
  - **Response (`200 OK`)**:
    ```json
    {
      "query": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers?",
      "parsed_schema": {
        "raw_prompt": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers?",
        "topic": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers?",
        "on_screen_text": null,
        "figure_type": "chart",
        "temporal": null
      },
      "results_count": 3,
      "hits": [
        {
          "hit_rank": 1,
          "video_id": "vid_9f8a2c1b",
          "video_title": "Stanford CS231n - Lecture 9",
          "segment_id": "seg_012",
          "timestamp": 774.0,
          "end_timestamp": 820.0,
          "confidence": 0.94,
          "reason": "Matched bar chart labeled with ILSVRC winners and on-screen label '19 layers' for VGG.",
          "matched_modalities": ["ocr", "asr", "visual"],
          "keyframe_thumbnail_url": "/api/v1/media/keyframes/vid_9f8a2c1b/seg_012.jpg",
          "slide_snippet": "ILSVRC 2014 Winners: VGG (19 layers)",
          "speech_snippet": "...as you can see in this bar graph comparison..."
        }
      ]
    }
    ```
  - **Edge Case (No confident matches)**:
    If no candidates pass the confidence threshold:
    ```json
    {
      "query": "...",
      "parsed_schema": { ... },
      "results_count": 0,
      "hits": []
    }
    ```
    (Frontend renders a clear "No matching moment found" message).

---

#### 2.4 Media Serving & Streaming

* `GET /api/v1/media/videos/{video_id}`
  - **Purpose**: Stream video file supporting HTTP Byte-Ranges (`206 Partial Content`; `416` with `Content-Range: bytes */size` for unsatisfiable ranges) for instantaneous seeking in the React HTML5 `<video>`.

* `GET /api/v1/media/keyframes/{video_id}/{segment_id}.jpg`
  - **Purpose**: Serve slide keyframe snapshot images for hit preview cards and timeline scrubbing previews.

---

### 3. Error Handling & Status Codes

Standard HTTP status codes are used consistently:
- `200 OK`: Request succeeded.
- `202 Accepted`: Background job queued.
- `204 No Content`: Successful deletion.
- `400 Bad Request`: `VIDEO_UNSUPPORTED_FORMAT`.
- `403 Forbidden`: `ADMIN_ENDPOINTS_DISABLED`.
- `404 Not Found`: `VIDEO_NOT_FOUND`, `CORPUS_NOT_FOUND`, `JOB_NOT_FOUND`, `FILE_NOT_FOUND`, `KEYFRAME_NOT_FOUND`.
- `413 Content Too Large`: `VIDEO_TOO_LARGE`.
- `416 Range Not Satisfiable`: `RANGE_NOT_SATISFIABLE`.
- `422 Unprocessable Entity`: FastAPI/Pydantic schema validation error (standard FastAPI body, no `code`).
- `500 Internal Server Error`: Backend runtime exception (details sanitized in production).

Error response structure:
```json
{
  "detail": {
    "code": "VIDEO_UNSUPPORTED_FORMAT",
    "message": "Only MP4, MKV, MOV, and WEBM formats are supported."
  }
}
```

---

## Consequences

### Positive
- **Clear Decoupling**: React developers can build against mock schemas or Swagger UI docs (`/docs`) independently of backend ML pipeline maturation.
- **Async Resilience**: Prevents connection timeouts on long video indexing runs via the job/polling pattern.
- **Native Video Scrubbing**: Built-in HTTP Range streaming enables immediate playback jumps when clicking search result timestamps.
- **Transparent Search**: Returning `parsed_schema` and `matched_modalities` gives users confidence and clarity into why a timestamp was chosen.

### Trade-offs / Mitigations
- **Polling Overhead**: Requires the React client to poll job status every few seconds. *Mitigation*: We can adopt WebSockets or Server-Sent Events (SSE) in a future iteration if multi-client live progress becomes a bottleneck.
- **Storage Management**: Serving local video streams and cached keyframes requires backend disk space. *Mitigation*: Support cleanup policies via `DELETE /api/v1/videos/{video_id}`.
