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

### 2.1 Touchpoint A: Video Ingestion & State Tracking
- **Endpoint:** `POST /api/v1/videos/upload` (`multipart/form-data`) $\rightarrow$ returns `202 Accepted` with `{ video_id, job_id, status: "queued" }`.
- **Background Polling:** `GET /api/v1/jobs/{job_id}` polled periodically (every 1.5–2s) until `status === "completed"`.
- **UI Indication:** In `VideoList.tsx`, processing videos display a non-intrusive status indicator (pulsing indicator / badge `[Processing...]`) next to the duration instead of a blocking modal.
- **Initial Load:** On initial component mount, the frontend fetches `GET /api/v1/videos` to populate previously indexed lectures.

### 2.2 Touchpoint B: Natural Language Search & Rich Evidence Display
- **Endpoint:** `POST /api/v1/search`
  - **Payload:**
    ```json
    {
      "query": "Where did the lecturer show the bar graph comparing VGG-19?",
      "target": { "type": "video", "id": "vid_9f8a2c1b" },
      "max_results": 5,
      "min_confidence": 0.40,
      "enable_vlm_verification": true
    }
    ```
- **Assistant Chat Bubble Presentation (`ChatStream.tsx`):**
  - **Interactive Timestamp Pill:** `⏱ [MM:SS]` (clicking immediately navigates to preview and seeks).
  - **Confidence Rating Badge:** e.g., `94% Confidence`.
  - **Multimodal Badges:** Visual tags for matched modalities (`[Visual]`, `[OCR]`, `[Speech]`).
  - **Human-Readable Reason:** Display backend explanation (`hit.reason`).
  - **Expandable Evidence Accordion:** Clean dropdown showing exact slide text (`slide_snippet`) and spoken words (`speech_snippet`).

### 2.3 Touchpoint C: Video Preview & Default Segment Navigation
- **Endpoint:** `GET /api/v1/videos/{video_id}`
- **Default Display:** On entering `VideoPreview.tsx`, the right panel automatically displays all pre-extracted lecture slide segments (`SegmentSummary[]`).
- **Interactivity:** Clicking any slide segment immediately seeks the HTML5 video player to `start_time` and triggers `.play()`.
- **Search Highlighting:** When search hits exist from the chat stream, matching segments are highlighted or filtered.

### 2.4 Touchpoint E: Transport & Dev Server Proxy
- **HTTP Client:** Centralized, typed API service built with `axios` under `frontend/src/services/api.ts`.
- **Vite Proxy:** In `frontend/vite.config.ts`, `/api` is proxied to `http://localhost:8000` during local development (`npm run dev`), matching production `nginx.conf` routing in Docker Compose.

---

## 3. Deferred / Out-of-Scope Items (Session 1)

1. **HTTP Byte-Range Media Streaming (`Touchpoint D`):**
   - Backend `media.py` is currently in mock mode (raising `501`).
   - Frontend will use local Blob URLs for uploaded videos and simulation fallback for backend-seeded demo videos until binary streaming is finalized.
2. **Corpora / Batch Ingestion (`/api/v1/corpora`):**
   - Deferred; single-lecture workflows are prioritized first.
3. **Deep Reprocessing Mode Trigger (`POST /videos/{id}/reprocess`):**
   - Deferred; `basic` mode is default.
4. **VLM Verification Switch:**
   - Kept enabled by default in search payloads (`enable_vlm_verification: true`).
