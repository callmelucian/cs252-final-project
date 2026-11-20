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
        Player["Video Player (Video.js)"]
        SearchUI["Prompt and Query Interface"]
        Timeline["Slide Segment Timeline"]
    end

    subgraph Gateway["Reverse Proxy & Media Server"]
        Nginx["Nginx (Container: 80)"]
    end

    subgraph BackendApp["Backend Application Server (FastAPI :8000)"]
        API["FastAPI /api/v1"]
        VideoCtrl["Video and Corpus Router"]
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
        LexIndex["Lexical Keyword Index (BM25Plus / FTS5)"]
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
App
├── Navbar (App branding, corpus selector, upload modal trigger)
├── MainContent
│   ├── LeftPanel: Video Navigation & Playback
│   │   ├── VideoPlayerView (HTML5/Video.js container with custom controls)
│   │   ├── SegmentTimelineBar (Interactive slide segments bar beneath the player)
│   │   └── CurrentSlideInfoCard (Active slide OCR snippet, detected figures, time span)
│   └── RightPanel: Search & Intelligence
│       ├── SearchBar (Natural-language prompt input + filter options)
│       ├── QueryAnalysisBadge (Displays parsed topic, target figure, on-screen text)
│       └── SearchResultsList
│           ├── SearchHitCard (Rank, timestamp, confidence badge, matched modalities)
│           │   ├── KeyframeThumbnailPreview (Clickable thumbnail to jump video time)
│           │   └── MatchExplanation (Reasoning why this moment matched the prompt)
│           └── EmptyStateView ("No confident match found" fallback)
└── UploadModal (File drag-and-drop, title input, basic vs. deep mode selector, progress bar)
```

### 3.2 State Management & User Flows

1. **Video Ingestion Flow**:
   - User drops a lecture video (`.mp4`, `.mkv`, `.webm`) into the upload dialog.
   - Client sends multipart request `POST /api/v1/videos/upload`.
   - Receives `202 Accepted` with `job_id`.
   - React activates a polling hook (`useJobPolling`) querying `GET /api/v1/jobs/{job_id}` every 2 seconds.
   - Status updates are rendered dynamically (`segmenting` $\rightarrow$ `transcribing` $\rightarrow$ `ocr` $\rightarrow$ `completed`).

2. **Search & Retrieval Flow**:
   - User types a query (e.g., *"bar graph of VGG-19 compared with 6 other models"*).
   - Client issues `POST /api/v1/search`.
   - Response renders the decomposed `parsed_schema` for query transparency and the ranked list of `SearchHit` items.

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
- **Byte-Range Streaming**: Communicates with `/api/v1/media/videos/{video_id}` using standard HTTP `Range` headers, ensuring instantaneous seeking without buffering the entire lecture.

---

## 4. Backend Architecture (FastAPI + Asynchronous Pipelines)

The backend is organized into decoupled layers to keep API response times fast while processing heavy vision, audio, and language models.

### 4.1 Layered Service Architecture

```text
backend/
├── main.py                  # Entry point, CORS setup, router registration, DB table creation
├── app/
│   ├── core/                # Core configurations
│   │   ├── database.py      # SQLite connection engine, session factory, runtime directories
│   │   └── search_index.py  # SearchIndexManager (FAISS dense + BM25Plus lexical indices)
│   ├── models/              # SQLAlchemy database ORM entities
│   │   └── db_models.py     # CorpusModel, VideoModel, SegmentModel, JobModel
│   ├── schemas/             # Pydantic data transfer models (Request/Response contracts)
│   │   ├── common.py        # Enums (PreprocessingMode, VideoStatus, JobStage, FigureType)
│   │   ├── video.py         # Video upload, listing, and detailed segment response schemas
│   │   ├── corpus.py        # Corpus creation and list schemas
│   │   ├── job.py           # Background job status and reprocess schemas
│   │   └── search.py        # Search request, parsed query schema, and search hit schemas
│   ├── routers/             # Controllers (HTTP Endpoint Handlers)
│   │   ├── videos.py        # /videos (upload, list, details, delete, reprocess)
│   │   ├── corpora.py       # /corpora (create, list collections)
│   │   ├── jobs.py          # /jobs (poll asynchronous task progress)
│   │   ├── search.py        # /search (execute prompt query)
│   │   └── media.py         # /media (byte-range video streaming, keyframe images)
│   └── services/            # Business logic orchestration
│       ├── video_service.py # Video persistence and metadata retrieval
│       ├── corpus_service.py# Collection management
│       ├── job_service.py   # Job tracking and status lifecycle
│       └── search_service.py# Hybrid search coordination and ranking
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
    Worker->>DB: Update JobModel (transcribing 50%)
    Worker->>DB: Update JobModel (indexing 90%)
    Worker->>DB: Complete JobModel (completed 100%)
```

---

### 4.3 Offline Processing & Indexing Pipeline

Every uploaded lecture is segmented into discrete slide units:

```mermaid
flowchart LR
    V["Raw Video File"] --> S1["1. Frame Sampler (1 fps)"]
    S1 --> S2["2. Slide Transition Detector"]
    S2 --> S3["3. Keyframe Extraction & Hash"]

    S2 --> P1["Parallel A: ASR (Whisper)"]
    S3 --> P2["Parallel B: OCR (EasyOCR)"]
    S3 --> P3["Parallel C: Figure Detector"]

    P1 --> FUSE["Segment Synthesis"]
    P2 --> FUSE
    P3 --> FUSE

    FUSE --> EMB["4. Multimodal Embeddings"]
    EMB --> D_IDX["FAISS Dense Index"]
    FUSE --> L_IDX["BM25Plus Lexical Index"]
    FUSE --> SQL["SQLite Database"]
```

1. **Frame Sampling**: Video is sampled at ~1 fps to capture visual changes without redundant frame processing.
2. **Slide Transition Detection**: Calculates structural similarity / pixel histogram differences across consecutive frames to detect slide changes.
3. **Keyframe Selection & Hashing**: Picks a representative keyframe for each segment and computes `keyframe_hash` to identify recurring slides (e.g., agenda, recaps).
4. **Speech-to-Text (ASR)**: Whisper generates word-level timestamps `(word, timestamp)` which are partitioned into the corresponding slide time windows `[start_time, end_time]`.
5. **Optical Character Recognition (OCR)**: Extracts visible headings, bullet points, and code lines from keyframes.
6. **Figure Detection**: Detects regions representing charts, diagrams, tables, equations, and code blocks with bounding boxes and color palettes.
7. **Embedding & Dual Indexing**: Encodes OCR text, speech, and keyframes into dense vectors and populates FAISS and BM25Plus.

---

### 4.4 Online Search & Multi-Modal Retrieval Engine

```mermaid
flowchart TD
    Prompt["User Prompt Query"] --> Parse["1. Query Decomposition (QuerySchema)"]
    Parse --> Filter["2. Hard Constraint Filtering"]
    
    Filter --> DenseLookup["Dense Vector Search (FAISS)"]
    Filter --> LexLookup["Lexical Search (BM25Plus)"]

    DenseLookup --> ScoreFusion["3. Multi-Modal Score Fusion"]
    LexLookup --> ScoreFusion
    
    ScoreFusion --> Dedup["4. Deduplication & Temporal Resolution"]
    
    Dedup --> VLM{"5. VLM Verify?"}
    VLM -->|Yes| ReRank["Re-rank top-K candidates"]
    VLM -->|No| Output["Return Ranked SearchHit List"]
    ReRank --> Output
```

- **Query Decomposition**: Parses freeform natural language into structured constraints (`QuerySchema`).
- **Constraint Filtering**: Quickly narrows candidate segments (e.g. discarding slides with no charts when a chart is explicitly requested).
- **Score Fusion**: Combines dense vector similarity (conceptual match) with lexical BM25 scores (exact keywords/names) and visual attribute matches.
- **Deduplication**: Merges slides sharing identical keyframe hashes so repeated agenda slides do not flood top results.
- **VLM Verification**: Optionally confirms top candidate keyframes using a multimodal vision model before final response generation.

---

## 5. Data & Storage Architecture

### 5.1 Storage Breakdown & Separation of Concerns

| Storage Component | Technology | File / Path Location | Description |
| :--- | :--- | :--- | :--- |
| **Media Blobs** | Local Filesystem | `backend/uploads/`<br>`backend/media/`<br>`backend/keyframes/` | Raw lecture video uploads, processed video clips, and extracted slide keyframe JPEG images. |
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
        string file_path
        float duration
        string resolution
        float fps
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
        string keyframe_path
        text ocr_text
        text asr_transcript
        boolean has_figures
        text figures_json
    }

    JOBS {
        string id PK
        string video_id FK
        string mode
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
- **FAISS `IndexFlatIP`**: Embeddings from `SentenceTransformers` (384 dimensions) are normalized such that inner product equals cosine similarity.
- **BM25Plus**: Overcomes the short-document score penalty of standard BM25, ensuring that concise slide headlines or short speech segments receive balanced ranking.
- **Persistence**: Indices and document token metadata are stored per-video or per-corpus in `backend/indices/` and loaded automatically on startup.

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
    end

    BE_Container --- V_Data
    BE_Container --- V_Uploads
    BE_Container --- V_Media
    BE_Container --- V_Keyframes
    BE_Container --- V_Indices
```

- **Frontend Container**: Multi-stage Docker build producing an optimized Nginx image serving static React assets and proxying API traffic.
- **Backend Container**: Python 3.12-slim container with pre-installed OpenCV/FFmpeg shared libraries, running Uvicorn.
- **Data Persistence**: Host-mounted volumes ensure SQLite database records, uploaded video binaries, keyframe snapshots, and FAISS indices persist across container rebuilds.
