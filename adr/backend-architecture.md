# Backend Architecture for Prompt-Guided Navigation in Lecture Videos

## Status

Accepted

## Context

Our system ("Prompt-Guided Navigation in Lecture Videos") requires a robust, scalable backend architecture to support two distinct processing regimes:
1. **Asynchronous Offline Preprocessing**: Handling long-running video ingestion pipelines (frame sampling, slide transition detection, OCR, ASR transcription, figure detection, and vector/lexical indexing) without blocking HTTP requests.
2. **Low-Latency Online Retrieval**: Parsing natural-language prompts into structured schemas, filtering candidates across dual indexes (lexical and vector), scoring multimodal matches, deduplicating recurring slides, optionally verifying top candidates with a Vision-Language Model (VLM), and serving media assets (video byte-range streaming and keyframe thumbnails).

We need an architectural blueprint that decouples API routing, background job orchestration, offline processing pipelines, online search execution, and storage components.

### Computational Thinking Analysis

1. **Decomposition**:
   - *API Presentation Layer*: FastAPI routers (`/videos`, `/jobs`, `/search`, `/media`) handling authentication, request validation, and HTTP responses.
   - *Job Orchestration Layer*: Background task queue and async workers decoupling CPU/GPU-intensive tasks from the web server.
   - *Offline Pipeline*: Modular stages (`Frame Sampler` $\rightarrow$ `Slide Transition Detector` $\rightarrow$ parallel `ASR`/`OCR`/`Figure Detector` $\rightarrow$ `Embedding Generator` $\rightarrow$ Dual Indexers).
   - *Online Pipeline*: Query parsing (`QuerySchema`) $\rightarrow$ Hard constraint filtering $\rightarrow$ Multi-modal scoring & fusion $\rightarrow$ Deduplication & temporal resolution $\rightarrow$ VLM re-ranking.
   - *Storage Layer*: File storage for raw video/keyframes, metadata DB for segment/job state, and dual indexes (lexical + vector).

2. **Pattern Recognition**:
   - Long-running media processing follows the **Asynchronous Task Queue / Job Polling pattern** (`202 Accepted` + progress polling) to avoid client timeouts.
   - Slide lectures exhibit piecewise-constant visual properties; indexing at the **Segment level** (~50 slide states/hour) rather than raw frames (3,600 fps/hour) dramatically optimizes storage and search latency.
   - Retrieval follows a **Dual-Index Multi-Modal Fusion pattern** combining keyword matching (exact text/code) with dense vector similarity (semantic/visual cues).

3. **Abstraction**:
   - The central data abstraction across both offline and online pipelines is the `Segment` entity (`video_id`, `start`, `end`, `keyframe_hash`, `ocr_text`, `figures`, `asr_words`, `embeddings`).
   - The online engine treats individual scoring engines (OCR, ASR, visual) as interchangeable scorers producing normalized confidence scores that feed into a central fusion function.

4. **Algorithm Design (Interaction & Execution Workflow)**:
   - *Video Ingestion*: Upload $\rightarrow$ Save file $\rightarrow$ Enqueue background job $\rightarrow$ Sample 1 fps $\rightarrow$ Detect slide transitions $\rightarrow$ Extract keyframe & hash $\rightarrow$ Parallel ASR + OCR + Figure detection $\rightarrow$ Generate embeddings $\rightarrow$ Populate Lexical & Vector indices + Metadata DB $\rightarrow$ Set job status to `completed`.
   - *Search & Navigation*: Query prompt $\rightarrow$ Parse to `QuerySchema` $\rightarrow$ Apply hard constraints $\rightarrow$ Score modalities (OCR, ASR, visual) $\rightarrow$ Merge segment scores $\rightarrow$ Deduplicate recurring slides & resolve temporal constraints $\rightarrow$ (Optional) VLM verify top-$K$ $\rightarrow$ Return ranked `SearchHit[]`.

---

## Decision

We adopt a modular, layered architecture for the FastAPI backend as modeled below.

### 1. High-Level Architecture

```mermaid
flowchart TB
    subgraph Client["React Frontend"]
        UI["User Interface"]
    end

    subgraph API["FastAPI Server — /api/v1"]
        Router["API Router"]
        VideoCtrl["Video & Corpus\nController"]
        JobCtrl["Job Controller"]
        SearchCtrl["Search Controller"]
        MediaCtrl["Media Controller"]
    end

    subgraph TaskQueue["Background Task Queue"]
        Worker["Async Worker"]
    end

    subgraph OfflinePipeline["Offline Processing Pipeline"]
        direction TB
        Sampler["1. Frame Sampler\n(~1 fps)"]
        Segmenter["2. Slide Transition\nDetector"]
        ASR["3. ASR Engine\n(Word-level timestamps)"]
        OCR["4. OCR Extractor\n(Slide text, code)"]
        FigDet["5. Figure Detector\n(Type, bbox, colors)"]
        Embedder["6. Embedding Generator\n(ocr_vec, asr_vec,\nkeyframe_vec, figure_vecs)"]
    end

    subgraph OnlinePipeline["Online Search Pipeline"]
        direction TB
        Parser["1. Prompt Parser\n→ QuerySchema"]
        Filter["2. Hard Constraint\nFilter"]
        Scorer["3. Multi-Modal\nScorer"]
        Ranker["4. Rank, Dedup\n& Temporal Resolution"]
        VLM["5. VLM Verifier\n(optional re-rank)"]
    end

    subgraph Storage["Storage Layer"]
        FileStore["File Store\n(Videos, Keyframes)"]
        LexIndex["Lexical / Keyword\nIndex"]
        VecIndex["Vector Similarity\nIndex"]
        MetaDB["Metadata DB\n(Segments, Jobs,\nVideo records)"]
    end

    %% Client → API
    UI -- "POST /videos/upload\n(multipart)" --> Router
    UI -- "GET /jobs/{id}\n(poll progress)" --> Router
    UI -- "POST /search\n(NL prompt)" --> Router
    UI -- "GET /media/videos/{id}\n(byte-range stream)" --> Router
    UI -- "GET /media/keyframes/..." --> Router

    %% Router → Controllers
    Router --> VideoCtrl
    Router --> JobCtrl
    Router --> SearchCtrl
    Router --> MediaCtrl

    %% Video upload flow
    VideoCtrl -- "save file" --> FileStore
    VideoCtrl -- "enqueue job\n(202 Accepted)" --> TaskQueue

    %% Background processing
    TaskQueue --> Worker
    Worker --> Sampler
    Sampler --> Segmenter
    Segmenter --> ASR
    Segmenter --> OCR
    Segmenter --> FigDet
    ASR --> Embedder
    OCR --> Embedder
    FigDet --> Embedder

    %% Pipeline outputs → Storage
    Embedder -- "vectors" --> VecIndex
    Embedder -- "terms" --> LexIndex
    Segmenter -- "keyframes" --> FileStore
    Worker -- "Segment records\n& job status" --> MetaDB

    %% Job polling
    JobCtrl -- "read status" --> MetaDB

    %% Search flow
    SearchCtrl --> Parser
    Parser --> Filter
    Filter -- "candidates from\nindexes" --> LexIndex
    Filter -- "candidates from\nindexes" --> VecIndex
    Filter --> Scorer
    Scorer --> Ranker
    Ranker --> VLM
    VLM -- "ranked SearchHit[]" --> SearchCtrl

    %% Media serving
    MediaCtrl -- "stream / serve" --> FileStore
```

### 2. Offline Processing Pipeline Detail

```mermaid
flowchart LR
    V["Raw Video\n(mp4/mkv/webm)"] --> S1["Frame Sampler\n~1 fps"]
    S1 --> S2["Slide Transition\nDetector"]
    S2 --> KF["Keyframe\nExtraction & Hash"]

    S2 --> S3a["ASR\n(faster-whisper)"]
    KF --> S3b["OCR + formulas\n(PP-StructureV3)"]
    KF --> S3c["Figure Detector\n(chart, diagram,\ntable, equation, code)"]

    S3a --> SEG["Segment Record\n{video_id, start, end,\nkeyframe_hash, ocr_text,\nfigures[], asr_words[]}"]
    S3b --> SEG
    S3c --> SEG

    SEG --> EMB["Embedding\nGenerator"]
    EMB --> IDX_L["Lexical Index"]
    EMB --> IDX_V["Vector Index"]
    SEG --> DB["Metadata DB"]
    KF --> FS["File Store\n(keyframes)"]
```

### 3. Online Search Pipeline Detail

```mermaid
flowchart LR
    Q["User Prompt\n(natural language)"] --> P["Prompt Parser"]
    P --> QS["QuerySchema\n{topic, on_screen_text,\nfigure_type,\nvisual_attrs, temporal}"]

    QS --> F["Hard Constraint Filter"]
    F -- "lexical lookup" --> LI["Lexical Index"]
    F -- "vector search" --> VI["Vector Index"]

    F --> SC["Multi-Modal Scorer"]
    SC --> |"OCR match\n+ ASR match\n+ Visual match"| FUSE["Score Fusion\n(per segment)"]

    FUSE --> R["Rank & Dedup"]
    R --> |"group near-duplicate\nslides, apply\ntemporal constraint"| T["Temporal\nResolution"]

    T --> VLM{"VLM Verify?\n(enabled)"}
    VLM -- "yes" --> RE["VLM Re-rank\ntop-K keyframes"]
    VLM -- "no" --> OUT
    RE --> OUT["Ranked Results\n(timestamp, reason,\nconfidence, modalities)"]
```

### 4. Key Interactions & Contract Mapping

| Interaction | Client Trigger | Execution Mode | Endpoints |
|---|---|---|---|
| **Video Ingestion** | Upload lecture video | Async background job | `POST /api/v1/videos/upload`<br>`GET /api/v1/jobs/{id}` |
| **Reindex** | Rebuild a video's indices with the current embedder (no re-ingestion) | Synchronous HTTP | `POST /api/v1/videos/{id}/reindex` |
| **Search & Retrieval** | Submit natural-language prompt over the checked videos | Async route, single HTTP request | `POST /api/v1/search` |
| **Video Scrubbing** | Click timestamp hit | HTTP Byte-Range (`206 Partial Content`) | `GET /api/v1/media/videos/{id}` |
| **Keyframe Preview** | Hover / hit thumbnail display | Static asset delivery | `GET /api/v1/media/keyframes/{vid}/{seg}.jpg` |

---

## Consequences

### Positive
- **Clear Separation of Concerns**: Independent development and scaling of API endpoints, compute-heavy offline workers, and search logic.
- **Async Non-Blocking Operations**: Uploads and heavy ML pipelines never block the main web thread.
- **Segment-Level Efficiency**: Minimizes vector index size and query scoring overhead by exploiting lecture slide structure.
- **Multimodal Expressiveness**: Accommodates speech-anchored, visual-anchored, on-screen text, compound, and temporal queries via dedicated scoring components.

### Trade-offs & Mitigations
- **Worker Coordination**: Requires managing task state and progress updates. *Mitigation*: Track discrete job stages (`queued`, `segmenting`, `transcribing`, `ocr`, `figure_detection`, `indexing`, `completed`) in the metadata store with clear status reporting.
- **Storage Footprint**: Keeping raw videos, sampled keyframes, and vector indexes on disk. *Mitigation*: Provide explicit deletion endpoints (`DELETE /api/v1/videos/{video_id}`) to purge all associated artifacts.
