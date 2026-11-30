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

The canonical UI is `App.tsx` + `VideoList.tsx` (library sidebar, grouped by corpus folder),
`VideoSearchLayout.tsx` (search box and ranked results), `VideoPreview.tsx` (native HTML5 `<video>`
player and segment panel), `UploadVideoModal.tsx` (upload queue), `ManageCorpusDrawer.tsx` (folders),
`ReprocessModal.tsx` (re-index a lecture) and `SettingsModal.tsx`. There is no chat UI and no Video.js.

### 2.1 Touchpoint A: Video Ingestion & State Tracking
- **Endpoint:** `POST /api/v1/videos/upload` (`multipart/form-data`: `file`, optional `title`, `corpus_id`, `effort`) $\rightarrow$ `202 Accepted` with `{ video_id, title, job_id, status: "queued", message, effort }`. Only `.mp4`, `.mkv`, `.mov`, `.webm` are accepted (`400 VIDEO_UNSUPPORTED_FORMAT`); files above `MAX_UPLOAD_BYTES` (default 1 GiB) get `413 VIDEO_TOO_LARGE`. There are no basic/deep modes; `effort` is the hardware effort level picked in the upload modal (`GET /system/hardware`).
- **Live progress:** `watchJob()` in `services/api.ts` follows `GET /api/v1/jobs/{job_id}/events` (Server-Sent Events) and falls back to polling `GET /api/v1/jobs/{job_id}` every 2 s when the stream is unavailable. One watcher per video, kept in a ref `Map` and stopped on completion, failure, deletion and unmount; a `404` / `event: gone` removes the job.
- **UI Indication:** `VideoList.tsx` shows `Indexing N%`, a progress bar, per-stage chips (Slides, Visual, Speech, Slide text, Final) and the job's effort level; the upload queue row mirrors the job stage. A processing video whose `searchable` is true can already be checked for search ("Searchable · partial"). A ready video indexed without a modality (`completed_with_errors`) shows a "Partial" warning.
- **Failures are shown, not hidden:** a failed upload or job marks the video `failed` (warning badge with the error) and shows an error toast. A local playable fallback for a failed upload exists only when `VITE_USE_MOCK=1`.
- **Initial Load / Reload:** on mount the frontend loads `GET /api/v1/corpora` and `GET /api/v1/videos` and, for every video with an `active_job_id`, resumes watching that job.

### 2.2 Touchpoint B: Natural Language Search & Evidence Display
- **Endpoint:** `POST /api/v1/search`. The frontend searches **every checked, searchable video** (`ready`, or `processing` with `searchable: true`): one id is sent as `target.type: "video"`, several as `target.type: "videos"`:
    ```json
    {
      "query": "Where did the lecturer show the bar graph comparing VGG-19?",
      "target": { "type": "videos", "ids": ["vid_9f8a2c1b", "vid_1a2b3c4d"] },
      "max_results": 10,
      "min_confidence": 0.40,
      "enable_vlm_verification": true
    }
    ```
  `max_results` (5, 10 or 20) and `enable_vlm_verification` come from the Settings modal (stored per browser). Backend `warnings` (e.g. a searched video is still being indexed) are listed above the results, and hits from a partial index carry a "Partial index" pill.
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

### 2.6 Touchpoint F: Folders, Re-indexing & Settings
- **Folders (`ManageCorpusDrawer.tsx`):** create `POST /corpora`, rename `PATCH /corpora/{id}`, delete `DELETE /corpora/{id}` (videos become uncategorized), merge `POST /corpora/{id}/merge`, move a folder's lectures `POST /videos/move`. The UI changes only after the server confirms; errors are shown as toasts.
- **Re-index (`ReprocessModal.tsx`, row button in the sidebar):** `POST /videos/{id}/reprocess` with an optional `effort` (full pipeline, then watched like an upload; `409 JOB_IN_PROGRESS` while a job runs) or `POST /videos/{id}/reindex` (re-embed only).
- **Settings (`SettingsModal.tsx`):** search preferences above, the default effort level for uploads, and `GET /system/info` — real server storage and a read-only list of the engine behind each pipeline stage (flags mock stages).

---

## 3. Out of Scope

1. **Corpus search target:** `target.type: "corpus"` exists in the API, but the UI searches the checked videos (checking a folder checks all its videos).
2. **Accounts:** the login page and guest gate are a front-end mock (`services/auth.ts`); the backend has no users or sessions yet (a design is in `docs/plans/user-management-and-preprocessing-efficiency.md` on branch `ccr-6438daac-22cev8`).
