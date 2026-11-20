# API Design Between Frontend (React) and Backend (FastAPI)

## Status

Accepted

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
   - **Task/Job Orchestration (`/api/v1/jobs`)**: Tracking asynchronous video preprocessing jobs (basic vs. deep modes) without blocking HTTP requests.
   - **Search & Retrieval (`/api/v1/search`)**: Executing prompt queries against indexed videos or collections, returning ranked timestamps, matched modalities, and confidence scores.
   - **Media Streaming & Assets (`/api/v1/media`)**: Streaming video segments and serving keyframe/figure thumbnail images for UI display.

2. **Pattern Recognition**:
   - Long-running pipelines (like video segmentation, ASR, and OCR) cannot complete within a standard synchronous HTTP request timeout (~30s). We recognize the **Asynchronous Job / Polling pattern**: `POST /videos/upload` returns `202 Accepted` with a `job_id`, and `GET /jobs/{job_id}` returns progress metrics until `status: "completed"`.
   - Search results follow a standard **Ranked Hit List pattern** common to search engines: total candidates, query decomposition breakdown (for user transparency/debugging), and an ordered array of timestamp hits with explanations.
   - Media streaming follows the **HTTP Byte-Range pattern** (`Range: bytes=...`, `206 Partial Content`) natively handled by FastAPI/Starlette to enable instant video scrubbing.

3. **Abstraction**:
   - The frontend does not need to know internal ML pipeline specifics (e.g., whether Whisper, Vosk, EasyOCR, or Tesseract is running; whether FAISS or Qdrant stores the vectors).
   - The API abstracts these internals into unified, strongly typed payloads: `Segment`, `SearchResult`, `VideoMetadata`, and `JobStatus`.

4. **Algorithm Design (Interaction Recipe)**:
   - *Ingestion Flow*:
     1. User uploads a video through React $\rightarrow$ `POST /api/v1/videos/upload` (multipart/form-data with processing mode: `basic` or `deep`).
     2. FastAPI saves the file, enqueues background processing, and returns `{ video_id, job_id, status: "queued" }` with HTTP `202`.
     3. React polls `GET /api/v1/jobs/{job_id}` at dynamic intervals (e.g., every 2s) displaying stage progress (`segmenting`, `transcribing`, `indexing`).
     4. When job status reaches `completed`, the video enters `ready` state.
   - *Search Flow*:
     1. User submits a query (e.g., *"bar graph of VGG-19 compared with 6 other models"*) with target `video_id` or `corpus_id`.
     2. React issues `POST /api/v1/search`.
     3. FastAPI parses query, filters hard constraints, scores multimodal indices, groups recurring slides, and returns ranked results with timestamps, thumbnails, and reasoning.
     4. User clicks a result card $\rightarrow$ React player seeks to `timestamp` using the media stream URL (`/api/v1/media/videos/{video_id}`).

---

## Decision

We define a standardized RESTful API under the `/api/v1` namespace using JSON payloads for data exchange and standard HTTP status codes.

### 1. Data Schemas (Pydantic / TypeScript Aligned)

```typescript
// Shared Types
type FigureType = "chart" | "diagram" | "image" | "table" | "equation" | "code";
type JobStage = "queued" | "segmenting" | "transcribing" | "ocr" | "figure_detection" | "indexing" | "completed" | "failed";
type PreprocessingMode = "basic" | "deep";

// Parsed Prompt Schema (Exposed for search inspection)
interface QuerySchema {
  raw_prompt: string;
  topic?: string;
  on_screen_text?: string;
  figure_type?: FigureType;
  visual_attrs?: {
    colors?: string[];
    shapes?: string[];
  };
  temporal?: string;
}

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
    - `file`: Video binary (`mp4`, `mkv`, `mov`, `webm`).
    - `title` (optional): User-friendly title.
    - `mode` (optional): `basic` (default) or `deep`.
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
          "created_at": "2026-10-31T14:00:00Z"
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
  - **Purpose**: Trigger deep preprocessing on a video that was previously processed under basic mode.
  - **Response (`202 Accepted`)** returns new `job_id`.

---

#### 2.3 Search & Navigation

* `POST /api/v1/search`
  - **Purpose**: Execute a natural-language navigation search over a video or corpus.
  - **Request Body**:
    ```json
    {
      "query": "At which moment did the lecturer show a bar graph describing the VGG model with 19 layers?",
      "target": {
        "type": "video",
        "id": "vid_9f8a2c1b"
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
        "topic": "VGG model with 19 layers",
        "on_screen_text": "19 layers",
        "figure_type": "chart",
        "visual_attrs": { "shapes": ["bar graph"] },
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
          "matched_modalities": ["visual", "ocr"],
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
  - **Purpose**: Stream video file supporting HTTP Byte-Ranges (`206 Partial Content`) for instantaneous seeking in React HTML5 `<video>` or video players (e.g., Video.js).

* `GET /api/v1/media/keyframes/{video_id}/{segment_id}.jpg`
  - **Purpose**: Serve slide keyframe snapshot images for hit preview cards and timeline scrubbing previews.

---

### 3. Error Handling & Status Codes

Standard HTTP status codes are used consistently:
- `200 OK`: Request succeeded.
- `202 Accepted`: Background job queued.
- `204 No Content`: Successful deletion.
- `400 Bad Request`: Validation failure (e.g., unsupported video format or invalid parameters).
- `404 Not Found`: Resource (`video_id`, `job_id`, `segment_id`) does not exist.
- `422 Unprocessable Entity`: FastAPI/Pydantic schema validation error.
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
