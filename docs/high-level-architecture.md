# High-Level System Architecture Documentation

> **Project**: Prompt-Guided Navigation in Lecture Videos  
> **Course**: CS252 Computational Thinking | Group 05  
> **Target Scope**: End-to-end architecture describing the React Frontend, FastAPI Backend, Offline Ingestion Pipeline, Online Search Engine, and Persistent Data Layer.

---

## Table of Contents

1. [Executive Architectural Summary](#1-executive-architectural-summary)
2. [End-to-End System Topology](#2-end-to-end-system-topology)
3. [Frontend Architecture (React + Vite + TypeScript)](#3-frontend-architecture-react--vite--typescript)
   - [3.1 Component Hierarchy & Layout](#31-component-hierarchy--layout)
   - [3.2 State Management & User Flows](#32-state-management--user-flows)
   - [3.3 Media Player & Timeline Synchronization](#33-media-player--timeline-synchronization)
4. [Backend Architecture (FastAPI + Asynchronous Pipelines)](#4-backend-architecture-fastapi--asynchronous-pipelines)
   - [4.1 Layered Service Architecture](#41-layered-service-architecture)
   - [4.2 Asynchronous Job Orchestration](#42-asynchronous-job-orchestration)
   - [4.3 Offline Processing & Indexing Pipeline](#43-offline-processing--indexing-pipeline)
   - [4.4 Online Search & Multi-Modal Retrieval Engine](#44-online-search--multi-modal-retrieval-engine)
5. [Data & Storage Architecture](#5-data--storage-architecture)
   - [5.1 Storage Breakdown & Separation of Concerns](#51-storage-breakdown--separation-of-concerns)
   - [5.2 Relational Data Model (SQLite + SQLAlchemy)](#52-relational-data-model-sqlite--sqlalchemy)
   - [5.3 Hybrid Search Indices (FAISS + BM25Plus)](#53-hybrid-search-indices-faiss--bm25plus)
6. [Deployment & Container Architecture](#6-deployment--container-architecture)

---

## 1. Executive Architectural Summary

The system is designed around the key observation that **lecture videos have piecewise-constant visual structure**:
- Rather than indexing thousands of raw video frames (e.g. 3,600 frames/hour at 1 fps), the system extracts discrete **Slide Segments** (~30–60 slide states per lecture hour).
- Each segment bundles aligned speech transcripts (ASR), on-screen text and code (OCR), visual figure attributes (charts, diagrams), and multimodal embeddings into a unified `Segment` unit.
- The **React Frontend** provides an interactive search interface and a video player with instant timestamp scrubbing.
- The **FastAPI Backend** decouples ingestion through an asynchronous job queue and executes low-latency hybrid search (dense FAISS vector retrieval + sparse BM25 lexical matching).

---

## 2. End-to-End System Topology

```mermaid
flowchart TB
    subgraph Client["Frontend Client (Port 3000)"]
        UI["React SPA (Vite + TypeScript)"]
        Player["Video Preview (native HTML5 video)"]
        SearchUI["Search Layout (VideoSearchLayout)"]
        Timeline["Segment / Matched Moments Panel"]
    end

    subgraph Gateway["Reverse Proxy & Media Server"]
        Nginx["Nginx (Container: 80)"]
    end

    subgraph BackendApp["Backend Application Server (FastAPI :8000)"]
        API["FastAPI /api/v1"]
        VideoCtrl["Video, Corpus and Metadata Routers"]
        JobCtrl["Job Status Router"]
        SearchCtrl["Search and Retrieval Router"]
        MediaCtrl["Media Streaming Router"]
    end

    subgraph Processing["Processing & Execution Pipelines"]
        TaskQueue["Async Job Orchestrator"]
        OfflinePipe["Offline Preprocessing Pipeline"]
        OnlineEngine["Online Multi-Modal Retrieval Engine"]
    end

    subgraph DataLayer["Storage & Data Persistence"]
        FS_Videos["Local File Storage (uploads & media)"]
        FS_Keyframes["Keyframe Image Storage (keyframes)"]
        MetaDB["Metadata Database (SQLite WAL mode)"]
        DenseIndex["Dense Vector Index (FAISS IndexFlatIP)"]
        LexIndex["Lexical Keyword Index (BM25Plus)"]
    end

    UI -->|HTTP Requests| Nginx
    Nginx -->|Proxy API| API
    Nginx -->|Serve Static SPA| UI

    API --> VideoCtrl
    API --> JobCtrl
    API --> SearchCtrl
    API --> MediaCtrl

    VideoCtrl -->|Save Raw Video| FS_Videos
    VideoCtrl -->|Enqueue Job| TaskQueue
    TaskQueue -->|Execute Steps| OfflinePipe
    OfflinePipe -->|Keyframe JPEGs| FS_Keyframes
    OfflinePipe -->|Metadata and Timestamps| MetaDB
    OfflinePipe -->|Vectors and Tokens| DenseIndex
    OfflinePipe -->|Vectors and Tokens| LexIndex

    JobCtrl -->|Poll Progress| MetaDB

    SearchCtrl --> OnlineEngine
    OnlineEngine -->|Dense Lookup| DenseIndex
    OnlineEngine -->|Keyword Lookup| LexIndex
    OnlineEngine -->|Segment Details| MetaDB

    MediaCtrl -->|HTTP Range Stream 206| FS_Videos
    MediaCtrl -->|Serve Keyframe JPEGs| FS_Keyframes
    Player -.->|Seek and Scrub| MediaCtrl
```

---

## 3. Frontend Architecture (React + Vite + TypeScript)

The frontend is built as a single-page application (SPA) focused on responsive lecture exploration, search transparency, and smooth video navigation.

### 3.1 Component Hierarchy & Layout

```text
App (src/App.tsx: video list state, job pollers, search, screen routing)
├── Input screen
│   ├── VideoList (src/components/VideoList.tsx)
│   │   ├── UPLOAD VIDEO button (.mp4 / .mkv / .mov / .webm file picker)
│   │   ├── Select all + per-video checkboxes (only `ready` videos can be checked)
│   │   └── Video rows (title, duration, or job stage + progress % + progress bar,
│   │       failed badge with the error, delete button)
│   └── VideoSearchLayout (src/components/VideoSearchLayout.tsx)
│       ├── Query box (searches every checked, ready video)
│       ├── Staged waiting state while the search runs
│       └── Ranked result cards (keyframe thumbnail, timestamp, confidence,
│           reason, slide/speech snippets, OCR / Audio / Visual pills)
└── Preview screen
    └── VideoPreview (src/components/VideoPreview.tsx)
        ├── Native HTML5 <video> with custom play/scrub/volume controls
        └── Right panel: "Slide Segments" (all segments, when opened from the list)
            or "Matched Moments" (search hits, when opened from a result) with a toggle
```

All HTTP calls go through `src/services/api.ts` (axios). There is no chat UI, upload modal or
Video.js player.

### 3.2 State Management & User Flows

1. **Video Ingestion Flow**:
   - User picks a lecture video (`.mp4`, `.mkv`, `.mov`, `.webm`); the row appears immediately as processing.
   - Client sends multipart `POST /api/v1/videos/upload` and receives `202 Accepted` with `job_id`.
   - `App.tsx` starts one poller per video (`GET /api/v1/jobs/{job_id}` every 2 s), stored in a ref `Map` and cleared on completion, failure, deletion and unmount.
   - The row shows the stage (`queued` → `segmenting` → `transcribing` → `ocr` → `indexing` → `completed`) and `progress_percent`.
   - Upload/indexing failures mark the video `failed` and show an error toast (local fallback only with `VITE_USE_MOCK=1`).
   - After a page reload, `GET /api/v1/videos` returns `latest_job` per video and polling resumes for videos still processing.

2. **Search & Retrieval Flow**:
   - User types a query (e.g., *"bar graph of VGG-19 compared with 6 other models"*).
   - Client issues `POST /api/v1/search` with `target: {type: "videos", ids: [...checked ready videos]}` (or `type: "video"` for one).
   - Hits from all searched videos are ranked together; clicking one opens the preview on "Matched Moments" and seeks to it.

### 3.3 Media Player & Timeline Synchronization

- **Instant Seeking**: Clicking any timestamp or thumbnail sets the player's current playback position directly:
  ```typescript
  const seekTo = (timestampInSeconds: number) => {
    if (playerRef.current) {
      playerRef.current.currentTime = timestampInSeconds;
      playerRef.current.play();
    }
  };
  ```
- **Byte-Range Streaming**: Communicates with `/api/v1/media/videos/{video_id}` using standard HTTP `Range` headers (`206`; `416` for unsatisfiable ranges), ensuring instantaneous seeking without buffering the entire lecture.
- **Real media time**: seeks use the media's own seconds. If the segment timeline is longer than the media, the timeline is clamped and a warning toast is shown (proportional mapping is used only in mock mode).

---

## 4. Backend Architecture (FastAPI + Asynchronous Pipelines)

The backend is organized into decoupled layers to keep API response times fast while processing heavy vision, audio, and language models.

### 4.1 Layered Service Architecture

```text
backend/
├── main.py                  # Entry point, CORS (CORS_ORIGINS), router registration, table creation + migrations, model preload
├── app/
│   ├── core/
│   │   ├── database.py      # SQLite engine/session, storage dirs, lightweight column migrations
│   │   ├── paths.py         # Relative <-> absolute media paths (portable across Windows/Docker)
│   │   ├── search_index.py  # SearchIndexManager (FAISS IndexFlatIP dense + BM25Plus lexical)
│   │   ├── text_tokenizer.py# Shared tokenizer (stopwords, light stemming) for BM25 + relevance gate
│   │   └── logging_config.py
│   ├── models/db_models.py  # CorpusModel, VideoModel, SegmentModel, JobModel
│   ├── schemas/             # Pydantic contracts: common (enums), video, corpus, job, search,
│   │                        # metadata (canonical metadata.json), pipeline (stage I/O records)
│   ├── routers/
│   │   ├── videos.py        # /videos (upload, list, details, delete, reindex)
│   │   ├── metadata.py      # /videos/{id}/metadata, /metadata/extract, /metadata/export, /metadata/import (admin-gated)
│   │   ├── corpora.py       # /corpora (create, list)
│   │   ├── jobs.py          # /jobs/{job_id} (poll ingestion progress)
│   │   ├── search.py        # /search (async; one video, several videos or a corpus)
│   │   └── media.py         # /media (byte-range video streaming, keyframe images)
│   ├── services/            # Business logic used by the routers
│   │   ├── video_service.py, corpus_service.py, job_service.py, search_service.py
│   │   ├── metadata_service.py, metadata_extractor.py (OpenCV stream metadata)
│   │   └── mock_pipeline.py # Background-task adapter that runs the orchestrator
│   └── pipeline/            # Pluggable ML pipeline (one abstract base class per stage)
│       ├── orchestrator.py  # PipelineOrchestrator: ingestion, reindex, search
│       ├── ingestion/       # segmenter, asr, ocr, figures, embedder
│       └── retrieval/       # intent_parser, retrievers, ranker, verifier
└── tests/                   # unit / integration / e2e (pytest, mock stages)
```

### 4.2 Asynchronous Job Orchestration

Video preprocessing is non-blocking. HTTP request handlers immediately save the file and return HTTP `202 Accepted` with a tracking `job_id`:

```mermaid
sequenceDiagram
    autonumber
    actor Client as React Client
    participant Router as Videos Router
    participant Queue as Task Orchestrator
    participant DB as SQLite
    participant Worker as Background Pipeline

    Client->>Router: POST /api/v1/videos/upload
    Router->>DB: Create VideoModel & JobModel
    Router->>Queue: Enqueue task
    Router-->>Client: 202 Accepted (video_id, job_id)

    loop Every 2 Seconds
        Client->>Router: GET /api/v1/jobs/{job_id}
        Router->>DB: Query JobModel
        Router-->>Client: 200 OK (status, progress_percent)
    end

    Queue->>Worker: Start offline processing pipeline
    Worker->>DB: Update JobModel (segmenting 20%)
    Worker->>DB: Update JobModel (transcribing 40%)
    Worker->>DB: Update JobModel (ocr 60%: OCR + figures per slide)
    Worker->>DB: Update JobModel (indexing 95%)
    Worker->>DB: Complete JobModel (completed 100%)
```

---

### 4.3 Offline Processing & Indexing Pipeline

Every uploaded lecture is segmented into discrete slide units (`app/pipeline/orchestrator.py`,
`run_ingestion_pipeline`). Each stage has a mock implementation (`USE_REAL_*=0`) and a real one:

```mermaid
flowchart LR
    V["Raw Video File"] --> S1["1. Slide Segmenter (PySceneDetect ContentDetector + dHash64)"]
    V --> P1["2. ASR (faster-whisper, word timestamps)"]
    S1 --> P2["3+4. Per slide: OCR + formulas and figure layout (PP-StructureV3, one inference)"]

    P1 --> FUSE["Segment Synthesis"]
    P2 --> FUSE

    FUSE --> EMB["5. SigLIP2 embeddings (768-d, text + keyframe)"]
    EMB --> D_IDX["FAISS Dense Index"]
    FUSE --> L_IDX["BM25Plus Lexical Index"]
    FUSE --> SQL["SQLite Database"]
```

1. **Slide segmentation** (runs concurrently with ASR): PySceneDetect `ContentDetector` on frames sampled at `sample_fps`; one keyframe per segment is grabbed 1 s before its end (full resolution) and hashed with a 64-bit dHash (`keyframe_hash`).
2. **Speech-to-Text (ASR)**: faster-whisper (`ASR_MODEL`, default `distil-small.en` for English, `small` otherwise) produces word-level timestamps, partitioned into each slide's `[start_time, end_time]`. A slide with no words keeps an empty transcript.
3. **OCR + formulas**: PP-StructureV3 (`PP-OCRv6_small_det/rec`, `PP-FormulaNet_plus-S/L`) extracts slide text and LaTeX formulas. A slide whose dHash is within `OCR_REUSE_MAX_HAMMING` bits of the previous slide reuses its results.
4. **Figure detection**: layout boxes labelled chart/table/image/diagram from the same PP-StructureV3 inference (OCR and figures run back to back per slide and share one cached result).
5. **Embedding & dual indexing**: SigLIP2 (`google/siglip2-base-patch16-224`, 768-d) embeds the slide text and keyframe; FAISS and BM25Plus indices are rebuilt per video. Canonical `metadata.json` is exported.

### 4.4 Online Search & Multi-Modal Retrieval Engine

```mermaid
flowchart TD
    Prompt["User Prompt Query"] --> Parse["1. Rule-based intent parsing (QuerySchema)"]
    Parse --> DenseLookup["Dense Vector Search (FAISS, SigLIP2 query embedding)"]
    Parse --> LexLookup["Lexical Search (BM25Plus)"]
    DenseLookup --> Temporal["2. Temporal filter (only when 'first/second half' is asked)"]
    LexLookup --> Temporal
    Temporal --> ScoreFusion["3. Score fusion + relevance gate + boosts"]
    ScoreFusion --> VLM{"4. Verify?"}
    VLM -->|Yes| Verify["Gemini batch verification in rounds"]
    VLM -->|No| Output["Return Ranked SearchHit List"]
    Verify --> Output
```

- **Intent parsing**: `topic` (prompt minus parsed constraints), quoted `on_screen_text`, `figure_type`, and `temporal` (`first half` / `second half`, from explicit phrases only).
- **Temporal filter**: keeps segments whose midpoint lies in the requested half of their video.
- **Score fusion and relevance gate**: BM25 + 2 × dense cosine; segments must pass the content-word gate (see `docs/pipeline-models-and-hyperparameters.md`); figure-type matches ×1.20, quoted on-screen text matches ×1.25. Lexical hits are attributed to `ocr` and/or `asr` by which text holds the query terms; dense/figure matches to `visual`.
- **Verification**: candidates are verified by the Gemini model ladder in batches, for at most `SEARCH_MAX_VERIFY_ROUNDS` rounds.
- **Not implemented**: hard constraint filtering (figure type only boosts) and keyframe-hash deduplication of repeated slides.

---

## 5. Data & Storage Architecture

### 5.1 Storage Breakdown & Separation of Concerns

| Storage Component | Technology | File / Path Location | Description |
| :--- | :--- | :--- | :--- |
| **Media Blobs** | Local Filesystem | `backend/uploads/`<br>`backend/keyframes/` | Raw lecture video uploads and extracted slide keyframe JPEG images. Their DB paths are stored relative to these folders. |
| **Relational Metadata** | SQLite (WAL mode) | `backend/data/lecture_nav.db` | Structured database storing corpora, videos, segment timelines, OCR text, ASR transcripts, and job tracking records. |
| **Vector Similarity Index** | FAISS CPU (`IndexFlatIP`) | `backend/indices/{index_name}/dense.faiss` | L2-normalized embeddings for fast cosine similarity search across slide and speech vectors. |
| **Lexical Keyword Index** | BM25Plus (`rank_bm25`) | `backend/indices/{index_name}/metadata.json` | Tokenized inverted text representation for exact keyword, acronym, and code identifier matching. |

### 5.2 Relational Data Model (SQLite + SQLAlchemy)

```mermaid
erDiagram
    CORPORA ||--o{ VIDEOS : contains
    VIDEOS ||--o{ SEGMENTS : has
    VIDEOS ||--o{ JOBS : tracks

    CORPORA {
        string id PK
        string name
        string description
        datetime created_at
    }

    VIDEOS {
        string id PK
        string corpus_id FK
        string title
        string filename
        string file_path "relative to UPLOADS_DIR"
        float duration
        string resolution
        float fps
        int frame_count
        int file_size_bytes
        string status
        int slide_count
        datetime created_at
        datetime updated_at
    }

    SEGMENTS {
        string id PK
        string video_id FK
        int segment_index
        float start_time
        float end_time
        string keyframe_hash
        string keyframe_path "relative to KEYFRAMES_DIR"
        text ocr_text
        text ocr_json
        text asr_transcript
        text asr_words_json
        boolean has_figures
        text figures_json
    }

    JOBS {
        string id PK
        string video_id FK
        string mode "legacy, unused"
        string status
        int progress_percent
        text detail_message
        text error
        datetime started_at
        datetime finished_at
    }
```

### 5.3 Hybrid Search Indices (FAISS + BM25Plus)

The `SearchIndexManager` unifies dense and sparse indexing:
- **FAISS `IndexFlatIP`**: SigLIP2 embeddings (768 dimensions) are L2-normalized so inner product equals cosine similarity. Indices built with another dimension (old 384-d MiniLM indices) are detected and rebuilt with `POST /api/v1/videos/{id}/reindex` or `backend/scripts/reindex.py`.
- **BM25Plus**: Overcomes the short-document score penalty of standard BM25, ensuring that concise slide headlines or short speech segments receive balanced ranking.
- **Persistence**: Indices and document token metadata are stored per video in `backend/indices/<video_id>/` and loaded when a search touches that video.

`frame_count`, `file_size_bytes`, `ocr_json` and `asr_words_json` were added after the first schema; `run_schema_migrations` (`app/core/database.py`) adds them to existing SQLite files. There is no SQLite FTS5 index.

---

## 6. Deployment & Container Architecture

The application runs using **Docker Compose** with zero external daemon dependencies:

```mermaid
flowchart LR
    Browser["User Browser"] -->|Port 3000| FE_Container["frontend container (Nginx)"]
    FE_Container -->|Static Files| FE_Dist["React SPA Static Files"]
    FE_Container -->|Proxy API to 8000| BE_Container["backend container (FastAPI)"]

    subgraph HostVolumes["Host Persistent Volumes"]
        V_Data["./backend/data -> /app/data"]
        V_Uploads["./backend/uploads -> /app/uploads"]
        V_Media["./backend/media -> /app/media"]
        V_Keyframes["./backend/keyframes -> /app/keyframes"]
        V_Indices["./backend/indices -> /app/indices"]
        V_Cache["./backend/cache -> /app/cache (PaddleX models)"]
    end

    BE_Container --- V_Data
    BE_Container --- V_Uploads
    BE_Container --- V_Media
    BE_Container --- V_Keyframes
    BE_Container --- V_Indices
    BE_Container --- V_Cache
```

- **Frontend Container**: Multi-stage Docker build producing an optimized Nginx image serving static React assets and proxying API traffic.
- **Backend Container**: Python 3.12-slim container with pre-installed OpenCV/FFmpeg shared libraries, running Uvicorn. It reserves all NVIDIA GPUs (`deploy.resources.reservations.devices`); ASR/OCR fall back to CPU when none is usable.
- **Data Persistence**: Host-mounted volumes ensure SQLite database records, uploaded video binaries, keyframe snapshots, and FAISS indices persist across container rebuilds.
