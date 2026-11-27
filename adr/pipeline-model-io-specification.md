# Modular Pipeline Interface Specification: Model Inputs and Outputs

## Status

Accepted

## Context

Our system (**"Prompt-Guided Navigation in Lecture Videos"**) is designed as a **modular, plug-and-play architecture**. Different team members develop, benchmark, and optimize distinct machine learning and algorithmic modules independently (e.g., speech recognition, visual segmentation, OCR, visual layout detection, query parsing, and vector retrieval).

To allow any team member to plug in or replace any model without breaking upstream ingestion or downstream retrieval, the system must define strict **Input and Output Data Contracts** for every component in the pipeline.

This Architectural Decision Record (ADR) serves as the **definitive interface specification**:
- It specifies **only the inputs and outputs** (data types, shapes, coordinate systems, and constraints) for each pluggable stage.
- It intentionally does **not** prescribe internal algorithms, model weights, or private implementation details, ensuring that any module conforming to these contracts can be plugged in or out seamlessly.

---

### Computational Thinking Analysis

#### 1. Decomposition
The modular system is decomposed into independent, black-box processing stages across two decoupled pipelines:
* **Offline Video Processing Pipeline (Ingestion)**:
  1. *Visual Slide Segmenter & Keyframe Extractor*: Video binary to temporal segments and keyframe images.
  2. *Automated Speech Recognition (ASR) Engine*: Audio stream to speech transcript and word timestamps.
  3. *Optical Character Recognition (OCR) & Formula Engine*: Keyframe image to plain text, bounding boxes, and LaTeX formulas.
  4. *Visual Figure & Chart Detector / De-Renderer*: Keyframe image to figure classifications, bounding boxes, and structured tables.
  5. *Dense Embedding Generator*: Text / image to normalized metric vector embeddings.
* **Online Query Processing Pipeline (Retrieval & Verification)**:
  1. *Prompt Intent Parser*: Natural language query to structured query schema.
  2. *Lexical Keyword Retrieval Engine*: Query tokens to keyword relevance scores.
  3. *Dense Vector Retrieval Engine*: Query vector to semantic cosine similarity scores.
  4. *Multimodal Score Fusion & Candidate Ranker*: Multi-modal candidate scores to filtered, ranked candidate segments.
  5. *Vision-Language Model (VLM) Visual Verifier*: Keyframe + query to verified confidence and natural-language rationale.

#### 2. Pattern Recognition
* **Modular Plug-and-Play Pattern**: Individual modules adhere to standard input/output boundaries. A teammate can swap Faster-Whisper for PhoWhisper, PPStructureV3 for another OCR engine, or SigLIP 2 for another embedder without altering database schemas or API routes.
* **Coordinate Invariant Pattern**: All spatial coordinates across all visual models must be normalized to [0.0, 1.0]. This guarantees resolution invariance across 720p, 1080p, and 4K video sources.

#### 3. Abstraction
* **Model Independence**: Upstream orchestrators and downstream storage engines interact only with abstract data schemas (`SegmentRecord`, `OCRBlockRecord`, `FigureRecord`, `TimedWordRecord`, `QuerySchema`), never with model-specific internal objects (e.g. PyTorch tensors, CTranslate2 objects, or OpenCV handles).

#### 4. Algorithm Design
* **Independent Execution Flow**: Video visual segmentation and audio transcription run completely in parallel without cross-dependencies. Temporal synchronization occurs as a pure metadata alignment step once both stages complete.

---

## Decision

We establish the following modular input and output specifications for each pluggable component in both pipelines.

```mermaid
flowchart TD
    subgraph OfflinePipeline["Modular Offline Ingestion Pipeline (Pluggable Stages)"]
        direction TB
        V_IN["Raw Video (.mp4 / .webm)"] --> S1["1. Visual Slide Segmenter"]
        V_IN --> S2["2. ASR Speech Engine"]
        
        S1 -->|Keyframe Images| S3["3. OCR & Formula Engine"]
        S1 -->|Keyframe Images| S4["4. Figure & Chart Detector"]
        
        S1 -->|Slide Timings| S_SYNC["Temporal Metadata Aggregator"]
        S2 -->|Timed Words & Transcript| S_SYNC
        S3 -->|OCR Blocks & LaTeX| S_SYNC
        S4 -->|Figures & Tables| S_SYNC
        
        S_SYNC --> S5["5. Dense Embedding Generator"]
        S5 --> STORAGE["Storage Layer (SQLite + FAISS + BM25Plus + metadata.json)"]
    end

    subgraph OnlinePipeline["Modular Online Retrieval Pipeline (Pluggable Stages)"]
        direction TB
        Q_IN["User Prompt (Natural Language)"] --> Q1["1. Prompt Intent Parser"]
        Q1 -->|QuerySchema| Q2["2. Lexical & Vector Retrievers"]
        Q2 -->|Candidate Scores| Q3["3. Multimodal Fusion & Ranker"]
        Q3 -->|Top-K Candidates| Q4["4. VLM Visual Verifier (Optional)"]
        Q4 --> Q_OUT["Final SearchHits (Timestamped Results)"]
    end
```

---

### Part 1: Offline Video Processing Pipeline (Modular Ingestion)

#### Module 1: Visual Slide Segmenter & Keyframe Extractor

**Role**: Ingests raw video, detects visual transitions based purely on visual content changes, and extracts one stable representative keyframe image per slide.

##### Input Specification

| Parameter | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `video_path` | `str`, `Path` | Yes | Valid video file (`.mp4`, `.webm`, `.mov`, `.avi`) | Source lecture video file. |
| `min_duration` | `float` | No | Default `5.0` (seconds) | Minimum allowable segment duration to prevent over-segmentation. |
| `max_duration` | `float` | No | Default `180.0` (seconds) | Maximum segment duration before splitting. |

##### Output Specification: `List[SegmentRecord]`

| Field | Type | Format / Range | Description |
|---|---|---|---|
| `index` | `int` | Sequential from `1` | 1-based order of the slide segment. |
| `start_time` | `float` | Seconds (>= 0.0, 2 decimal precision) | Beginning timestamp of slide display. |
| `end_time` | `float` | Seconds (> start_time) | Ending timestamp of slide display. |
| `keyframe_path` | `str` | Relative path (`keyframes/{video_id}/{segment_id}.jpg`) | Path to saved JPEG keyframe image (640px width). |
| `keyframe_hash` | `str` | Hexadecimal string | Visual perceptual hash used for slide deduplication. |

---

#### Module 2: Automated Speech Recognition (ASR) Engine

**Role**: Extracts and transcribes the speech track into continuous text and word-level timestamps.

##### Input Specification

| Parameter | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `audio_input` | `str`, `Path`, `np.ndarray` | Yes | Audio file path or 16 kHz Mono PCM float32 array [-1.0, 1.0] | Lecture audio stream. |
| `language` | `Optional[str]` | No | `"en"`, `"vi"`, or `None` (auto-detect) | Target language hint. |

##### Output Specification: `ASRResultRecord`

| Field | Type | Format / Range | Description |
|---|---|---|---|
| `full_transcript` | `str` | UTF-8 plain text | Complete continuous speech transcript. |
| `words` | `List[TimedWordRecord]` | Array of word timestamp objects | Word-level alignment list (see below). |

##### Word Object Detail (`TimedWordRecord`)

| Field | Type | Format / Range | Description |
|---|---|---|---|
| `word` | `str` | UTF-8 string (trimmed) | Transcribed spoken token. |
| `start` | `float` | Seconds (>= 0.0, 2 decimal precision) | Word start timestamp. |
| `end` | `float` | Seconds (>= start) | Word end timestamp. |
| `confidence` | `float` | [0.0, 1.0] | Recognition confidence score. |

---

#### Module 3: Optical Character Recognition (OCR) & Mathematical Formula Engine

**Role**: Extracts all readable on-screen text, bounding boxes, and LaTeX equations from slide keyframes.

##### Input Specification

| Parameter | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `keyframe_image` | `str`, `Path`, `np.ndarray` | Yes | Image file path or RGB/BGR array (H, W, 3), dtype `uint8` | Keyframe image captured by segmenter. |

##### Output Specification: `OCRResultRecord`

| Field | Type | Format / Range | Description |
|---|---|---|---|
| `full_text` | `str` | Plain text | Concatenated slide text with headers and formatting. |
| `blocks` | `List[OCRBlockRecord]` | Array of localized text regions | Detailed bounding boxes (see below). |

##### Block Object Detail (`OCRBlockRecord`)

| Field | Type | Format / Range | Description |
|---|---|---|---|
| `text` | `str` | UTF-8 string | Recognized text or equation characters. |
| `bbox` | `List[float]` | Length 4: [x1, y1, x2, y2] in [0.0, 1.0] | Normalized coordinates (top-left to bottom-right). |
| `confidence` | `float` | [0.0, 1.0] | Character or word recognition confidence. |
| `is_formula` | `bool` | `True` / `False` | Mathematical formula indicator. |
| `latex` | `Optional[str]` | Valid LaTeX string (e.g. `\frac{a}{b}`) | Decoded LaTeX formula if `is_formula == True`. |

---

#### Module 4: Visual Figure & Chart Detector / De-Renderer

**Role**: Detects non-text graphical figures (charts, diagrams, tables, photos) and de-renders chart/table data into structured tables.

##### Input Specification

| Parameter | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `keyframe_image` | `str`, `Path`, `np.ndarray` | Yes | Image file path or RGB/BGR array (H, W, 3), dtype `uint8` | Keyframe image. |

##### Output Specification: `List[FigureRecord]`

| Field | Type | Format / Range | Description |
|---|---|---|---|
| `type` | `str` (Enum) | `"chart"`, `"diagram"`, `"image"`, `"table"`, `"equation"`, `"code"`, `"other"` | Categorical figure classification. |
| `bbox` | `List[float]` | Length 4: [x1, y1, x2, y2] in [0.0, 1.0] | Normalized bounding box coordinates. |
| `confidence` | `float` | [0.0, 1.0] | Detection confidence. |
| `dominant_colors` | `List[str]` | Hex strings (e.g. `["#1A2B3C"]`) | Dominant color palette of the figure. |
| `table_data` | `Optional[str]` | Markdown / CSV formatted string | Extracted numeric values if chart or table. |

---

#### Module 5: Dense Embedding Generator

**Role**: Computes fixed-dimensional metric vector representations for semantic similarity retrieval.

##### Input Specification

| Target | Parameter | Type | Constraints | Description |
|---|---|---|---|---|
| Text Embedding | `text`, `ocr_text`, `asr_text` | `str` | SigLIP 2 text length limit (long text is chunked) | Combined segment text plus the separate OCR / ASR texts used for weighting. |
| Visual Embedding (Optional) | `image` | path, `np.ndarray` or PIL image | Any size (processor resizes to 224×224) | Keyframe image. |

##### Output Specification

| Target | Output Vector | Dimensions | Constraints | Description |
|---|---|---|---|---|
| Segment Embedding | `embedding` | R^768 (`EMBEDDING_DIM`) | Float32, L2-normalized (norm = 1.0) | SigLIP 2 (`google/siglip2-base-patch16-224`): normalized mean of the text vector (0.6 OCR + 0.4 ASR) and the keyframe image vector; text-only or image-only when one is missing. Text and image share one 768-d space. |

---

### Part 2: Online Query Processing Pipeline (Modular Retrieval)

#### Module 1: Prompt Intent Parser

**Role**: Deconstructs raw natural-language search queries into a typed, structured query representation.

##### Input Specification

| Parameter | Type | Required | Constraints | Description |
|---|---|---|---|---|
| `raw_prompt` | `str` | Yes | 1 <= length <= 500 chars | User search prompt. |

##### Output Specification: `QuerySchema`

| Field | Type | Example | Description |
|---|---|---|---|
| `raw_prompt` | `str` | `"Show the slide comparing VGG-19 with a bar graph"` | Original prompt. |
| `topic` | `Optional[str]` | `"Show the slide comparing VGG-19 with a bar graph"` | Prompt minus parsed constraints (the default parser only removes temporal phrases). Drives dense retrieval and the relevance gate. |
| `on_screen_text` | `Optional[str]` | `"19 layers"` | Quoted on-screen text; OCR phrase matches are boosted. |
| `figure_type` | `Optional[str]` | `"chart"` | Requested figure type; matching segments are boosted. |
| `temporal` | `Optional["first half" \| "second half"]` | `"second half"` | Enforced: only segments whose midpoint lies in that half of the video are kept. |

Every field is applied by retrieval. The former `visual_attrs` (shapes/colors) field was removed because nothing could enforce it (no colour/shape data is extracted).

---

#### Module 2: Lexical Keyword Retrieval Engine

**Role**: Computes token-level keyword match strength between the query and indexed slide/speech text.

##### Input Specification

| Parameter | Type | Constraints | Description |
|---|---|---|---|
| `query_tokens` | `List[str]` | Non-empty list of lowercase strings | Extracted keywords and on-screen text tokens. |
| `target_id` | `str` | Valid video or corpus ID | Retrieval search target. |
| `top_k` | `int` | 1 <= k <= 50 (default 10) | Maximum candidates to return. |

##### Output Specification: `List[Tuple[str, float]]`

| Field | Type | Range | Description |
|---|---|---|---|
| `results` | `List[Tuple[str, float]]` | Array of `(segment_id, score)` | Candidate segment IDs with unconstrained BM25 keyword match score >= 0.0. |

---

#### Module 3: Dense Vector Retrieval Engine

**Role**: Computes inner-product cosine similarity between query embeddings and indexed segment embeddings.

##### Input Specification

| Parameter | Type | Constraints | Description |
|---|---|---|---|
| `query_vector` | `np.ndarray` (float32) | Shape (768,), L2-normalized | SigLIP 2 text embedding of the query topic. |
| `target_id` | `str` | Valid video or corpus ID | Retrieval search target. |
| `top_k` | `int` | 1 <= k <= 50 (default 10) | Maximum candidates to return. |

##### Output Specification: `List[Tuple[str, float]]`

| Field | Type | Range | Description |
|---|---|---|---|
| `results` | `List[Tuple[str, float]]` | Array of `(segment_id, score)` | Candidate segment IDs with cosine similarity score in [-1.0, 1.0]. |

---

#### Module 4: Multimodal Score Fusion & Candidate Ranker

**Role**: Fuses lexical scores, dense vector scores, and figure type filters into a unified ranked candidate list.

##### Input Specification

| Parameter | Type | Required | Description |
|---|---|---|---|
| `lexical_scores` | `List[Tuple[str, float]]` | Yes | Candidate matches from Lexical Engine. |
| `dense_scores` | `List[Tuple[str, float]]` | Yes | Candidate matches from Vector Engine. |
| `query_schema` | `QuerySchema` | Yes | Parsed prompt targets (relevance gate, figure / on-screen boosts). |
| `segment_texts_map` | `Dict[str, str]` | No | All text per segment (OCR + formulas + ASR + figure types) for the relevance gate. |
| `segment_ocr_map`, `segment_formula_map`, `segment_asr_map` | `Dict[str, str]` | No | Per-source text used for the on-screen boost and modality attribution. |
| `min_confidence` | `float` | No (default 0.40) | Minimum score cutoff [0.0, 1.0]. |
| `max_results` | `int` | No (default 5) | Maximum ranked results to return. |

##### Output Specification: `List[CandidateRecord]`

| Field | Type | Range | Description |
|---|---|---|---|
| `segment_id` | `str` | Valid segment ID | Matched lecture segment identifier. |
| `confidence` | `float` | [0.0, 1.0] | Fused composite match confidence score. |
| `matched_modalities` | `List[str]` | Subset of `["ocr", "asr", "visual"]`, in that order | `ocr`: query content terms occur in the slide text (OCR + formulas); `asr`: they occur in the speech transcript; `visual`: dense similarity or a matching figure type. |

---

#### Module 5: Vision-Language Model (VLM) Visual Verifier (Optional)

**Role**: Performs deep visual inspection of top candidate keyframes to verify visual compliance with prompt constraints and produce human-readable reasoning.

##### Input Specification

| Parameter | Type | Required | Description |
|---|---|---|---|
| `keyframe_image` | `str`, `Path`, `bytes` | Yes | Keyframe JPEG image of the candidate segment. |
| `raw_prompt` | `str` | Yes | Original user query string. |
| `segment_ocr` | `str` | Yes | OCR text preview of the candidate segment. |
| `segment_asr` | `str` | Yes | ASR transcript preview of the candidate segment. |

##### Output Specification: `VLMVerificationRecord`

| Field | Type | Range / Constraints | Description |
|---|---|---|---|
| `is_verified` | `bool` | `True` / `False` | Boolean confirmation of match intent. |
| `adjusted_confidence` | `float` | [0.0, 1.0] | Refined confidence score factoring visual proof. |
| `reason` | `str` | Concise sentence (< 200 chars) | Natural language explanation of why this moment matches. |

---

## Universal System Invariants for Pluggability

To ensure seamless drop-in interoperability, any implementation of the above modules **must satisfy these 4 invariants**:

1. **Normalized Spatial Coordinates**:
   All bounding boxes must follow `[x1, y1, x2, y2]` where:
   `0.0 <= x1 < x2 <= 1.0` and `0.0 <= y1 < y2 <= 1.0`.
   Coordinates are normalized relative to keyframe dimensions (`x / width`, `y / height`). Never pass raw pixel values.

2. **Standardized Temporal Units**:
   All timestamps (`start`, `end`, `timestamp`, `duration`) must be represented as float numbers in **seconds** with at least two decimal places of precision (100ms resolution). Never pass frame counts or milliseconds.

3. **L2-Normalized Embedding Vectors**:
   All embedding outputs (text or visual) must be unit vectors:
   `norm(v) = 1.0 +- 1e-5`.
   This allows inner product search (`IndexFlatIP`) to compute exact cosine similarity without score calibration.

4. **Normalized Confidence Scores**:
   All module confidence outputs must fall within the closed interval `[0.0, 1.0]`, where 0.0 represents complete uncertainty and 1.0 represents absolute certainty.

---

## Modular Contract Summary Matrix

| Module | Pluggable Role | Exact Input Contract | Exact Output Contract |
|---|---|---|---|
| **1. Visual Segmenter** | Ingestion | Video file path (`.mp4`), `min_duration`, `max_duration` | `List[SegmentRecord]` (start_time, end_time, keyframe_path, pHash) |
| **2. ASR Engine** | Ingestion | Audio file or 16 kHz Mono PCM float32 array, `language` | `full_transcript: str`, `words: List[TimedWordRecord]` |
| **3. OCR & Formula** | Ingestion | Keyframe image path or RGB array (H, W, 3) | `full_text: str`, `blocks: List[OCRBlockRecord]` (text, bbox [0,1], conf, LaTeX) |
| **4. Figure Detector** | Ingestion | Keyframe image path or RGB array (H, W, 3) | `figures: List[FigureRecord]` (type, bbox [0,1], colors, table_data) |
| **5. Dense Embedder** | Ingestion | Segment text (+ OCR/ASR parts) and/or keyframe image | Float32 vector R^768 (L2 normalized, SigLIP 2) |
| **6. Intent Parser** | Retrieval | User query string `raw_prompt` | `QuerySchema` (topic, on_screen_text, figure_type, temporal) |
| **7. Lexical Search** | Retrieval | `query_tokens: List[str]`, `target_id`, `top_k` | `List[Tuple[segment_id, score >= 0.0]]` |
| **8. Vector Search** | Retrieval | `query_vector: ndarray(768,)`, `target_id`, `top_k` | `List[Tuple[segment_id, cosine_sim in [-1.0, 1.0]]]` |
| **9. Multi-Modal Fusion** | Retrieval | Lexical scores + Vector scores + QuerySchema | `List[CandidateRecord]` (segment_id, confidence in [0.0, 1.0], modalities) |
| **10. VLM Verifier** | Retrieval | Keyframe JPEG + Prompt + OCR/ASR context | `is_verified: bool`, `adjusted_confidence in [0.0, 1.0]`, `reason: str` |

---

## Consequences

### Positive Consequences
1. **Total Implementation Freedom**: Team members can implement, test, and swap models (e.g., benchmark PaddleOCR vs EasyOCR vs Tesseract; benchmark Faster-Whisper vs PhoWhisper vs Whisper.cpp) without altering any database tables, backend routers, or teammate code.
2. **Independent Unit Testing & Mocking**: Every module can be tested in complete isolation using simple mock inputs and schema-conforming mock outputs.
3. **Parallel Video & Audio Ingestion**: By establishing a purely visual segmenter contract that does not consume speech pauses, video segmentation and audio transcription run completely in parallel upon video upload.
4. **Resolution & Hardware Invariance**: Normalized [0.0, 1.0] bounding boxes and standard float seconds ensure frontend overlays and database records remain compatible across different video resolutions and encoding standards.

### Negative Consequences & Mitigations
1. **Strict Validation Overhead**: Pluggable modules must strictly enforce type casting (e.g. ensuring bounding boxes are normalized to [0.0, 1.0] and vectors are L2-normalized).
   - *Mitigation*: The shared Pydantic models (`backend/app/schemas/metadata.py` and `src/schemas/segment.py`) automatically validate bounds and types at runtime.
