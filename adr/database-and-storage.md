# Database & Storage Choices for Lecture Video Navigation

## Status

Accepted

## Context

Our system ("Prompt-Guided Navigation in Lecture Videos") requires a persistent data and storage layer to support:
1. **Raw Video Files & Keyframe Thumbnails**: Storing large video binaries (hundreds of megabytes to gigabytes) and high-resolution JPEG slide keyframes extracted during preprocessing, with fast HTTP byte-range streaming for interactive video seeking.
2. **Relational Metadata & Segment Records**: Tracking corpora, videos, segmented slide states (timestamps, OCR text, ASR transcripts, figure metadata), and background job execution states.
3. **Search Embeddings & Lexical Keyword Indices**: Enabling fast hybrid retrieval across dense multimodal embeddings (OCR vectors, ASR vectors, keyframe visual vectors) and lexical/exact text matching (on-screen code snippets, terms, speaker transcripts).

### Core Architectural Principle: Two-Tier Storage Architecture

For a lecture video navigation system, **raw video binaries should almost never be stored directly inside a relational or document database as BLOBs**. Storing large video files in database tables degrades query performance, inflates database backup sizes, causes excessive memory consumption, and breaks efficient HTTP byte-range streaming (`206 Partial Content`).

Instead, the industry standard is a **two-tier architecture**:
1. **Object / File Storage**: Stores the raw video files (`.mp4`, `.webm`) and extracted keyframe images (`.jpg`).
2. **Database**: Stores only the video metadata, segments, timestamps, job states, text, and vector embeddings—referencing the physical media by its path or URL.

---

### Evaluated Options & Comparative Analysis

#### Part 1: Options for Storing Raw Videos

| Option | Architecture / Setup | Pros | Cons | Best Suited For |
|---|---|---|---|---|
| **Option A: Local Filesystem / Docker Bind Mounts** *(Selected)* | Videos saved to `./backend/uploads` or `./backend/media` mounted via Docker volumes | • Zero extra service setup<br>• Trivial to serve via FastAPI `FileResponse` / `StreamingResponse`<br>• Directly compatible with existing `docker-compose.yml` volumes | • Tied to single-node disk<br>• Doesn't scale across multiple worker containers without shared NFS | **Local development, academic course project, MVP** |
| **Option B: Self-Hosted S3-Compatible Object Store (MinIO)** | Add a `minio` container to `docker-compose.yml` | • Industry-standard S3 API (`boto3`)<br>• Built-in presigned URLs for streaming/upload<br>• Seamless transition to AWS S3 later | • One more Docker container to manage (~100–200MB RAM) | **Simulating cloud-native production locally with Docker** |
| **Option C: Cloud Object Storage (AWS S3 / Cloudflare R2 / GCS)** | Uploads go straight to S3/R2 buckets | • Unlimited storage<br>• Global CDN integration<br>• Zero local disk pressure | • Requires cloud account, API keys, and internet connection<br>• Potential egress costs (though Cloudflare R2 has zero egress) | **Production deployment & remote team sharing** |

#### Part 2: Options for Metadata & Segment Storage (The Database)

Your architecture requires tracking video records, segments (`ocr_text`, `asr_words`, `figures`), and background jobs:

| Database Option | Type | How It Fits Your Tech Stack | Recommendation |
|---|---|---|---|
| **SQLite (via SQLAlchemy / SQLModel)** *(Selected)* | Embedded file-based relational | • Zero setup (stored in `./backend/data/lecture_nav.db`)<br>• Built into Python runtime<br>• Fast read latency for segments and jobs | **Best for simplicity and getting started fast without daemon overhead** |
| **PostgreSQL (with `pgvector`)** | Relational + Vector extension | • Production standard for FastAPI<br>• With `pgvector`, it can store metadata **and** dense vector embeddings in one place<br>• Easily added to `docker-compose.yml` | **Best all-in-one relational + vector solution for full multi-container scale** |
| **MongoDB** | Document store | • Naturally stores hierarchical segment JSON (nested figure bounding boxes, speech timestamp arrays) | Good fit for JSON schemas, but adds container overhead and weak relational constraints |

#### Part 3: Options for Vector Indexing (Slide & Speech Embeddings)

Since your system performs semantic and visual search:

| Vector Option | Description | Pros | Cons |
|---|---|---|---|
| **FAISS (Local File / In-Memory)** *(Selected)* | Embedded vector library from Meta | Runs directly inside Python/FastAPI process; saves `.index` / `dense.faiss` files to disk (`./backend/indices`). Zero extra containers. | Requires explicit application-level persistence handling. |
| **ChromaDB / Qdrant (Embedded or Container)** | Dedicated vector database | Offers hybrid search (filtering by `video_id` + semantic search), simple Python API. | Higher memory footprint and additional dependency footprint. |

---

### Computational Thinking Analysis

1. **Decomposition**:
   Break storage into three distinct categories based on access patterns:
   - *Blob / Media Storage*: High throughput, large file size, sequential/range reads $\rightarrow$ raw videos and keyframe images.
   - *Relational Metadata Store*: ACID compliance, structured entities, foreign-key relationships, transactional consistency $\rightarrow$ video metadata, segments, and job progress.
   - *Search & Index Store*: Vector distance calculations (cosine similarity/inner product) and inverted text indices $\rightarrow$ multimodal embeddings and full-text keyword indices.

2. **Pattern Recognition**:
   - **Two-Tier Media Pattern**: Separates binary blob delivery from relational metadata query processing, protecting database memory buffers and optimizing video streaming.
   - **Local Volume Storage Pattern**: Storing media blobs directly on the filesystem mounted via Docker volumes avoids the network latency and operational complexity of running MinIO or S3 for a self-hosted single-node application.
   - **Embedded Database Pattern**: Using an embedded SQL engine eliminates external database daemons (e.g., PostgreSQL/MySQL), reducing Docker resource overhead while providing full SQL query power.
   - **Hybrid Retrieval Pattern**: Combining dense vector search (semantic similarity) with sparse lexical indexing (BM25/FTS) provides maximum precision for technical queries (e.g., exact code syntax and model names like "VGG-19").

3. **Abstraction**:
   - The application interacts with relational models via SQLAlchemy ORM, isolating database engine specifics from business logic.
   - Vector and lexical indexing are wrapped in a unified `SearchIndexManager` abstraction (`add_segments`, `search_dense`, `search_lexical`), concealing FAISS matrix operations and BM25 tokenization from routers.

4. **Algorithm Design (Storage & Retrieval Architecture)**:
   - *Ingestion Storage Workflow*:
     1. Video uploaded $\rightarrow$ streamed to `./backend/uploads/{video_id}{.mp4|.mkv|.mov|.webm}`; `videos.file_path` stores the path relative to `UPLOADS_DIR`.
     2. Preprocessing pipeline extracts keyframe JPEGs $\rightarrow$ saved to `./backend/keyframes/{video_id}/{job_id}/seg_NNN.jpg` (one folder per run; a reprocess removes the previous run's folder once its segments are replaced); `segments.keyframe_path` stores `{video_id}/{job_id}/seg_NNN.jpg` (relative to `KEYFRAMES_DIR`, so one database works on a Windows host and in Docker).
     3. Metadata, segment timestamps, OCR strings, and ASR transcripts $\rightarrow$ inserted into SQLite (`lecture_nav.db`) via SQLAlchemy.
     4. Vectors normalized and indexed via FAISS $\rightarrow$ written to `./backend/indices/{video_id}/dense.faiss`.
     5. Tokenized text indexed via BM25Plus $\rightarrow$ metadata serialized to `./backend/indices/{video_id}/metadata.json`.
   - *Retrieval Workflow*:
     1. Query received $\rightarrow$ embedded and tokenized.
     2. Parallel lookup: FAISS dense search + BM25Plus lexical scoring.
     3. Combined scores retrieve full segment metadata from SQLite and keyframe paths from disk.

---

## Decision

Given that this is a university final project running locally with Docker:

### 1. Raw Videos & Keyframes: Option A (Local Filesystem via Docker Volumes)
- **Rationale**: Zero external service setup; perfectly suited for local single-node development; direct compatibility with FastAPI `StreamingResponse` for HTTP byte-ranges (`206 Partial Content`); trivial volume mounts in `docker-compose.yml`.
- **Implementation**:
  - Raw uploaded videos: `./backend/uploads/`
  - Extracted slide keyframes: `./backend/keyframes/`
  - Processed media/clips: `./backend/media/`
- **Volume Mounts**:
  ```yaml
  volumes:
    - ./backend/data:/app/data
    - ./backend/uploads:/app/uploads
    - ./backend/media:/app/media
    - ./backend/keyframes:/app/keyframes
    - ./backend/indices:/app/indices
  ```

### 2. Metadata & Segments: SQLite + SQLAlchemy
- **Rationale**: Embedded zero-configuration database; zero daemon overhead in Docker; native Python integration; instant startup; fully structured ACID schema via SQLAlchemy ORM.
- **Implementation**:
  - File path: `./backend/data/lecture_nav.db`
  - Optimizations: `PRAGMA foreign_keys=ON;` and `PRAGMA journal_mode=WAL;` (Write-Ahead Logging for non-blocking concurrent reads).
- **Core Entities**:
  - `CorpusModel`: `id`, `name`, `description`, `created_at`
  - `VideoModel`: `id`, `corpus_id`, `title`, `filename`, `file_path`, `duration`, `resolution`, `fps`, `status`, `slide_count`
  - `SegmentModel`: `id`, `video_id`, `segment_index`, `start_time`, `end_time`, `keyframe_hash`, `keyframe_path`, `ocr_text`, `asr_transcript`, `has_figures`, `figures_json`
  - `JobModel`: `id`, `video_id`, `mode`, `status`, `progress_percent`, `detail_message`, `error`, `started_at`, `finished_at`

### 3. Search Embeddings & Lexical Index: FAISS + rank_bm25 (BM25Plus)
- **Rationale**: FAISS runs in-process with C++ vector acceleration and requires zero extra containers; BM25Plus provides high precision for technical keywords, acronyms, and code identifiers where dense vectors experience semantic hallucination.
- **Implementation**:
  - Storage path: `./backend/indices/{index_name}/`
  - Encapsulated within `SearchIndexManager` (`dense.faiss` for 768-d SigLIP 2 vectors, `metadata.json` for tokenized texts, segment IDs and the stored embedding dimension).
  - SQLite FTS5 is not used; lexical search is BM25Plus only.

### Clean Upgrade Path
If the project evolves into a multi-node production deployment:
- Swap SQLite $\rightarrow$ **PostgreSQL + pgvector** (SQLAlchemy requires only updating `DATABASE_URL`, and `pgvector` unifies metadata and dense vectors).
- Swap Local Filesystem $\rightarrow$ **MinIO / AWS S3** (using `boto3` presigned URLs).

---

## Consequences

### Positive
- **Optimal Streaming & Scrubbing**: Serving video binaries directly from filesystem volumes avoids database buffer thrashing and enables instant seeking via HTTP byte-ranges.
- **Zero Daemon Overhead**: No PostgreSQL, Redis, Elasticsearch, or MinIO containers required; setup is 100% self-contained in Docker Compose.
- **Lightweight Memory Footprint**: Indexing at the slide *segment* level (~50 slide units/hour vs. 3,600 raw frames) keeps FAISS index memory usage under 10 MB for hundreds of lectures.
- **High Technical Precision**: Hybrid retrieval balances semantic topic exploration (FAISS) with exact keyword and code matching (BM25Plus).
- **Smooth Migration**: Clear upgrade roadmap to PostgreSQL + pgvector and S3/MinIO without rewriting business logic.

### Trade-offs & Mitigations
- **Single-Node Disk Boundary**: Local filesystem cannot be easily shared across distributed workers across multiple physical machines. *Mitigation*: Sufficient for university project and local Docker Compose deployment; can switch to MinIO/S3 if multi-node scaling is ever needed.
- **Disk Space Usage**: Videos and keyframes occupy local disk space. *Mitigation*: Handled via volume mounts, explicit deletion APIs (`DELETE /api/v1/videos/{video_id}`), and `.gitignore` entries.
