# Frontend-Backend Integration Specification
**Project:** Prompt-Guided Navigation in Lecture Videos  
**Scope:** Connecting React Frontend (`frontend/`) to FastAPI Backend (`backend/`)  
**Specification Version:** `1.0.0`  
**Status:** Approved & In-Implementation  

---

## 1. Overview & Architectural Principles

This document formalizes the integration contract between the React 19 / TypeScript frontend and the FastAPI backend service. 

```
+-------------------------------------------------------------------------------+
|                             Docker Compose Network                            |
|                                                                               |
|   +-----------------------+                    +--------------------------+   |
|   |    React Frontend     |  HTTP / REST JSON  |      FastAPI Backend     |   |
|   |  (Port 3000 / 5173)   | <----------------> |       (Port 8000)        |   |
|   +-----------------------+                    +--------------------------+   |
|               |                                              |                |
|       Vite Proxy / Nginx                        SQLite DB (lecture_nav.db)    |
|       Reverse Proxy (/api/)                     Media Storage (/app/uploads)  |
|                                                 Keyframes (/app/keyframes)    |
|                                                 FAISS & BM25 Indices          |
+-------------------------------------------------------------------------------+
```

---

## 2. Decided Implementation Contracts

The canonical UI is `App.tsx` + `VideoList.tsx` (library sidebar), `VideoSearchLayout.tsx`
(search box and ranked results) and `VideoPreview.tsx` (native HTML5 `<video>` player and
segment panel). There is no chat UI and no Video.js.

### 2.1 Touchpoint A: Video Ingestion & State Tracking
- **Endpoint:** `POST /api/v1/videos/upload` (`multipart/form-data`: `file`, optional `title`, `corpus_id`) $\rightarrow$ `202 Accepted` with `{ video_id, title, job_id, status: "queued", message }`. Only `.mp4`, `.mkv`, `.mov`, `.webm` are accepted (`400 VIDEO_UNSUPPORTED_FORMAT`); files above `MAX_UPLOAD_BYTES` (default 1 GiB) get `413 VIDEO_TOO_LARGE`. There are no basic/deep modes.
- **Background Polling:** `GET /api/v1/jobs/{job_id}` every 2 s until `status` is `completed` or `failed`. One poller per video, kept in a ref `Map` and cleared on completion, failure, deletion and unmount; a `404` stops polling.
- **UI Indication:** `VideoList.tsx` shows the job stage label and `progress_percent` (e.g. "Reading slides (OCR) · 60%") with a thin progress bar; `detail_message` is the tooltip.
- **Failures are shown, not hidden:** a failed upload or job marks the video `failed` (warning badge with the error) and shows an error toast. A local playable fallback for a failed upload exists only when `VITE_USE_MOCK=1`.
- **Initial Load / Reload:** on mount the frontend pages through `GET /api/v1/videos` (100 per page) and, for every `processing` video, resumes polling from `items[].latest_job.job_id`.

### 2.2 Touchpoint B: Natural Language Search & Evidence Display
- **Endpoint:** `POST /api/v1/search`. The frontend searches **every checked, `ready` video**: one id is sent as `target.type: "video"`, several as `target.type: "videos"`:
    ```json
    {
      "query": "Where did the lecturer show the bar graph comparing VGG-19?",
      "target": { "type": "videos", "ids": ["vid_9f8a2c1b", "vid_1a2b3c4d"] },
      "max_results": 10,
      "min_confidence": 0.40,
      "enable_vlm_verification": true
    }
    ```
  `max_results` is 5 per searched video, capped at 20.
- **Result cards (`VideoSearchLayout.tsx`):** keyframe thumbnail, `[MM:SS]` timestamp, confidence, the backend `reason`, slide/speech snippets, and modality pills — `OCR` (query terms on the slide), `Audio` (query terms in the speech transcript, modality `asr`) and `Visual` (dense similarity / figure-type match). A search shows a staged waiting state; only the latest search may update the results.

### 2.3 Touchpoint C: Video Preview & Segment Navigation
- **Endpoint:** `GET /api/v1/videos/{video_id}` (segments with `keyframe_thumbnail_url`).
- **Opened from the sidebar:** the right panel lists **all** extracted slide segments ("Slide Segments").
- **Opened from a search result:** the panel shows that video's hits as **"Matched Moments"**, with a button to switch to all segments and back.
- **Interactivity:** clicking a card seeks the `<video>` to the segment start and plays. Playback uses real media time; if the segment timeline is longer than the media the timeline is clamped and a warning toast is shown (proportional time mapping is a mock-mode-only aid).

### 2.4 Touchpoint D: Media Streaming
- `GET /api/v1/media/videos/{video_id}` streams the file with HTTP byte ranges (`206`, `416` with `Content-Range: bytes */<size>` for unsatisfiable ranges, suffix ranges supported).
- `GET /api/v1/media/keyframes/{video_id}/{segment_id}.jpg` serves the segment's keyframe image.

### 2.5 Touchpoint E: Transport & Dev Server Proxy
- **HTTP Client:** Centralized, typed API service built with `axios` under `frontend/src/services/api.ts`.
- **Vite Proxy:** In `frontend/vite.config.ts`, `/api` is proxied to `http://localhost:8000` during local development (`npm run dev`), matching production `nginx.conf` routing in Docker Compose.
- **CORS:** only needed when the browser calls the backend directly; allowed origins come from `CORS_ORIGINS`.

---

## 3. Out of Scope

1. **Corpora UI:** `/api/v1/corpora` and `target.type: "corpus"` exist in the API, but the UI searches checked videos instead.
2. **Rebuilding a video:** `POST /api/v1/videos/{id}/reindex` re-embeds stored segments (no UI button). The former `/reprocess` endpoint and basic/deep modes were removed.
3. **VLM Verification Switch:** kept enabled in search payloads (`enable_vlm_verification: true`).
