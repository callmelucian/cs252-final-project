# Modular Pipeline Integration Guide

This guide describes how team members can build, test, and integrate ML and algorithmic modules (ASR, visual segmentation, OCR, figure detection, dense retrieval, intent parsing, and VLM verification) into the CS252 **"Prompt-Guided Navigation in Lecture Videos"** platform.

The system uses a strictly decoupled, modular architecture conforming to [ADR: Pipeline Model I/O Specification](../adr/pipeline-model-io-specification.md).

---

## 1. Core Architecture & Pluggability

The architecture is divided into two decoupled pipelines:
1. **Offline Ingestion Pipeline**: Ingests raw lecture video files (`.mp4`), extracts slide keyframes and ASR speech transcripts concurrently, parses text/formulas and graphical figures, generates dense embeddings, and indexes everything into SQLite, FAISS, and BM25.
2. **Online Retrieval Pipeline**: Ingests natural-language queries, parses structured intent, performs lexical and dense vector candidate retrieval, fuses multimodal scores, and optionally verifies candidate keyframes via a Vision-Language Model (VLM).

```mermaid
flowchart TD
    subgraph Offline["Offline Ingestion Pipeline"]
        V["Raw Video (.mp4)"] --> S1["1. Visual Segmenter"]
        V --> S2["2. ASR Speech Engine"]
        S1 -->|Keyframe Images| S3["3. OCR & Formulas"]
        S1 -->|Keyframe Images| S4["4. Figure Detector"]
        S1 & S2 & S3 & S4 --> SYNC["Metadata Aggregator / DB"]
        SYNC --> S5["5. Dense Embedder"]
        S5 --> STORAGE["Vector Index (FAISS) & Lexical Index (BM25)"]
    end

    subgraph Online["Online Retrieval Pipeline"]
        Q["User Query"] --> Q1["1. Intent Parser"]
        Q1 --> Q2["2. Lexical & Vector Retrievers"]
        Q2 --> Q3["3. Multimodal Fusion & Ranker"]
        Q3 --> Q4["4. VLM Visual Verifier"]
        Q4 --> OUT["Search Hits (Timestamped Slides)"]
    end
```

---

## 2. Using the Shared Schemas

All contracts are standardized as Pydantic models. You can import them directly in your module code from `app.schemas.pipeline`:

```python
from app.schemas.pipeline import (
    SegmentRecord,
    TimedWordRecord,
    ASRResultRecord,
    OCRBlockRecord,
    OCRResultRecord,
    FigureRecord,
    FigureType,
    DenseEmbeddingRecord,
    QuerySchema,
    CandidateRecord,
    VLMVerificationRecord,
    SearchModality,
)
```


---

## 3. Four Universal System Invariants

Every module implementation must adhere to these 4 constraints:

1. **Normalized Spatial Coordinates**:
   - All bounding boxes are formatted as `[x1, y1, x2, y2]`.
   - Bounds must be strictly in the range `[0.0, 1.0]` relative to image width and height:
     `0.0 <= x1 < x2 <= 1.0` and `0.0 <= y1 < y2 <= 1.0`.
   - Never output raw pixel coordinates.
2. **Standardized Temporal Units**:
   - All timestamps (`start_time`, `end_time`, `start`, `end`) are float values in **seconds** (`>= 0.0`) with at least two decimal places of precision.
   - Never output frame numbers or milliseconds.
3. **L2-Normalized Embedding Vectors**:
   - Text and visual dense embeddings must have Euclidean length `||v||_2 = 1.0 ± 1e-5`.
4. **Normalized Confidence Scores**:
   - All confidence outputs must be normalized floats in `[0.0, 1.0]`.

---

## 4. Module Implementation Blueprints

### Module 1: Visual Slide Segmenter & Keyframe Extractor
**Input**: Video file path (`.mp4`), `min_duration: float = 5.0`, `max_duration: float = 180.0`.  
**Output**: `List[SegmentRecord]`.

```python
from pathlib import Path
from typing import List
from app.schemas.pipeline import SegmentRecord

def extract_slide_segments(video_path: Path, min_duration: float = 5.0) -> List[SegmentRecord]:
    # 1. Run visual transition detection (e.g. OpenCV / scene detection / pHash)
    # 2. Save representative keyframe JPEG images into keyframes/
    return [
        SegmentRecord(
            index=1,
            start_time=0.0,
            end_time=45.2,
            keyframe_path="keyframes/vid_demo/seg_001.jpg",
            keyframe_hash="d8c3b1a2f4",
        )
    ]
```

---

### Module 2: Automated Speech Recognition (ASR) Engine
**Input**: Audio path or 16 kHz Mono PCM float32 array, optional `language: str`.  
**Output**: `ASRResultRecord`.

```python
from app.schemas.pipeline import ASRResultRecord, TimedWordRecord

def transcribe_audio(audio_path: str, language: str = "en") -> ASRResultRecord:
    # Example using Faster-Whisper / PhoWhisper
    return ASRResultRecord(
        full_transcript="Welcome to deep learning. Today we study residual networks.",
        words=[
            TimedWordRecord(word="Welcome", start=0.2, end=0.7, confidence=0.98),
            TimedWordRecord(word="to", start=0.8, end=0.9, confidence=0.99),
            TimedWordRecord(word="deep", start=1.0, end=1.3, confidence=0.97),
            TimedWordRecord(word="learning.", start=1.4, end=1.9, confidence=0.98),
        ]
    )
```

---

### Module 3: Optical Character Recognition (OCR) & Mathematical Formula Engine
**Input**: Keyframe image (Path or RGB numpy array).  
**Output**: `OCRResultRecord`.

```python
from app.schemas.pipeline import OCRResultRecord, OCRBlockRecord

def extract_slide_text(keyframe_path: str) -> OCRResultRecord:
    # Example using PPStructureV3 / PaddleOCR
    return OCRResultRecord(
        full_text="Residual Learning Framework: F(x) + x",
        blocks=[
            OCRBlockRecord(
                text="Residual Learning Framework",
                bbox=[0.05, 0.08, 0.70, 0.16],
                confidence=0.98,
                is_formula=False,
            ),
            OCRBlockRecord(
                text="F(x) + x",
                bbox=[0.20, 0.30, 0.50, 0.40],
                confidence=0.95,
                is_formula=True,
                latex=r"F(x) + x",
            )
        ]
    )
```

---

### Module 4: Visual Figure & Chart Detector / De-Renderer
**Input**: Keyframe image (Path or RGB numpy array).  
**Output**: `List[FigureRecord]`.

```python
from typing import List
from app.schemas.pipeline import FigureRecord, FigureType

def detect_figures(keyframe_path: str) -> List[FigureRecord]:
    # Example using LayoutLM / ChartGemma / YOLO
    return [
        FigureRecord(
            type=FigureType.CHART,
            bbox=[0.10, 0.35, 0.90, 0.85],
            confidence=0.94,
            dominant_colors=["#4A90E2", "#E74C3C"],
            table_data="| Epoch | Accuracy |\n|---|---|\n| 10 | 0.91 |",
        )
    ]
```

---

### Module 5: Dense Embedding Generator
**Input**: Text string (max 512 tokens) and/or Keyframe image (file path, array, or PIL Image).  
**Output**: `DenseEmbeddingRecord` (768-d float32 array with $L_2$ norm = 1.0).

```python
import numpy as np
from app.schemas.pipeline import DenseEmbeddingRecord

def embed_slide(text: str, image_path: str = None) -> DenseEmbeddingRecord:
    # Example using Google SigLIP 2 (google/siglip2-base-patch16-224)
    # 768-d joint vision-language representation with balanced multimodal fusion
    # Ensure L2 normalization: v = v / np.linalg.norm(v)
    raw_vector = np.random.randn(768).astype(np.float32)
    unit_vector = raw_vector / np.linalg.norm(raw_vector)
    return DenseEmbeddingRecord(
        embedding=unit_vector.tolist(),
        dimension=768,
        target="multimodal" if text and image_path else ("text" if text else "visual"),
    )
```

---

### Module 6: Vision-Language Model (VLM) Visual Verifier
**Input**: Keyframe JPEG path, raw prompt string, segment OCR context, segment ASR transcript context.  
**Output**: `VLMVerificationRecord`.

```python
from app.schemas.pipeline import VLMVerificationRecord

def verify_candidate_keyframe(
    keyframe_path: str,
    raw_prompt: str,
    ocr_context: str,
    asr_context: str
) -> VLMVerificationRecord:
    # Inspect visual slide using VLM (e.g., Qwen2-VL, Gemini, GPT-4o-mini)
    return VLMVerificationRecord(
        is_verified=True,
        adjusted_confidence=0.92,
        reason="The keyframe shows the bar chart comparing ResNet and VGG error rates.",
    )
```

---

## 5. Pipeline Orchestrator Architecture

The pipeline orchestrator (`PipelineOrchestrator` in `backend/app/pipeline/orchestrator.py`) manages both offline ingestion and online retrieval workflows.

### Directory Structure & Modular Depth

```
backend/app/pipeline/
├── __init__.py                # Package exports
├── base.py                    # BasePipelineStage abstract contract
├── orchestrator.py            # PipelineOrchestrator coordinator
├── ingestion/                 # Modular offline stages
│   ├── __init__.py
│   ├── segmenter.py           # Module 1: Visual Segmenter & Keyframe Extractor
│   ├── asr.py                 # Module 2: ASR Speech Engine
│   ├── ocr.py                 # Module 3: OCR & Formula Engine
│   ├── figures.py             # Module 4: Figure & Chart Detector
│   └── embedder.py            # Module 5: Dense Embedding Generator
└── retrieval/                 # Modular online stages
    ├── __init__.py
    ├── intent_parser.py       # Module 6: Prompt Intent Parser
    ├── retrievers.py          # Modules 7 & 8: Lexical & Dense Vector Retrievers
    ├── ranker.py              # Module 9: Multimodal Fusion & Ranker
    └── verifier.py            # Module 10: VLM Visual Verifier
```

### Pluggable Orchestrator Usage

You can instantiate `PipelineOrchestrator` with your custom stage implementations:

```python
from app.pipeline import PipelineOrchestrator
from app.pipeline.ingestion.segmenter import PySceneDetectVisualSegmenter
from app.pipeline.ingestion.asr import FasterWhisperASREngine
from app.pipeline.ingestion.ocr import PPStructureV3OCREngine
from app.pipeline.ingestion.figures import PPStructureV3FigureDetector

orchestrator = PipelineOrchestrator(
    segmenter=PySceneDetectVisualSegmenter(),
    asr=FasterWhisperASREngine(),
    ocr=PPStructureV3OCREngine(),
    figures=PPStructureV3FigureDetector(),
)

# Run offline ingestion
await orchestrator.run_ingestion_pipeline(video_id="vid_demo", job_id="job_001")
```

### Environment Configuration & Real Model Flags

The default orchestrator dynamically selects stage implementations based on environment variables:

| Variable | Default | Allowed Values | Description |
|---|---|---|---|
| `USE_REAL_SEGMENTER` | `0` | `0`, `1`, `true`, `false` | When set to `1` or `true`, switches visual segmentation from default mock to `PySceneDetectVisualSegmenter` (ndhuy PySceneDetect ContentDetector). |
| `SEGMENTER_THRESHOLD` | `8.0` | Positive float | Scene change threshold for PySceneDetect ContentDetector (higher = fewer cuts). |
| `USE_REAL_ASR` | `0` | `0`, `1`, `true`, `false` | When set to `1` or `true`, switches ASR from default mock to `FasterWhisperASREngine` (faster-whisper CTranslate2). |
| `ASR_MODEL` | `distil-small.en` (`ASR_LANGUAGE=en`), else `small` | `tiny`, `base`, `small`, `medium`, `large-v3`, `large-v3-turbo`, `distil-small.en` | Whisper model size variant. |
| `ASR_DEVICE` | `cuda` | `cpu`, `cuda`, `gpu` | Computation device for ASR. Gracefully falls back to `cpu` if CUDA is requested but unavailable on the host. |
| `ASR_LANGUAGE` | `en` | `en`, `vi`, `auto`, etc. | Transcription language for speech recognition. Defaults to `"en"`. Set to `"auto"` for automatic language detection. |
| `USE_REAL_OCR` | `0` | `0`, `1`, `true`, `false` | When set to `1` or `true`, switches `ocr` and `figures` stages to use real PaddleOCR `PP-StructureV3` models. |
| `OCR_DEVICE` | `cuda` | `cpu`, `cuda`, `gpu` | Computation device for PaddleOCR. Gracefully falls back to `cpu` if CUDA is requested but unavailable on the host. |
| `OCR_FORMULA_MODEL` | `S` | `S`, `M`, `L` | Formula recognition model variant (`PP-FormulaNet_plus-S/M/L`). `S` is fastest; `L` is most accurate. |

#### External Tool Dependencies
- **FFmpeg is optional**: `FasterWhisperASREngine` uses PyAV (bundled with `faster-whisper`) to decode audio from video containers (`.mp4`, `.mkv`, etc.) in memory. Keyframes are grabbed with the `ffmpeg` CLI when it is on `PATH` (or `FFMPEG` points to it), otherwise with OpenCV (`cv2.VideoCapture`). The Docker image installs ffmpeg.

#### Shared Model Singleton (Zero-Redundancy Pipeline)
`PPStructureV3OCREngine` (Module 3) and `PPStructureV3FigureDetector` (Module 4) share the underlying `_PPStructureV3Singleton` instance in memory:
1. `ocr.process(keyframe)` runs layout, OCR and formula extraction on the image and caches the parsed output (a small LRU keyed by keyframe path + mtime, shared process-wide and thread-locked).
2. `figures.process(keyframe)` reuses that cached prediction, so it runs no second inference.

This holds because the orchestrator calls OCR and figure detection **back to back for each slide** (not all OCR first, then all figures), and the LRU keeps several entries so concurrent ingestion jobs do not evict each other's result. Result: one PP-StructureV3 inference per distinct keyframe; repeated slides (dHash within `OCR_REUSE_MAX_HAMMING` bits) need none.



---

## 6. Testing Strategy & Test Structure

The test suite is structured into three dedicated levels under `backend/tests/`:

```
backend/tests/
├── unit/                       # Isolated stage & algorithm tests (mocked I/O)
│   ├── test_pipeline_schemas.py
│   ├── test_segmenter_engine.py
│   ├── test_asr_engine.py
│   ├── test_ocr_engine.py
│   ├── test_embedder_engine.py
│   ├── test_ranker_figure_boost.py
│   ├── test_verifier_engine.py
│   └── test_orchestrator.py
├── integration/                # Service boundary and REST API integration tests
│   ├── test_videos.py
│   ├── test_metadata.py
│   ├── test_corpora.py
│   ├── test_jobs.py
│   ├── test_media.py
│   └── test_search.py
├── e2e/                        # End-to-end multi-stage pipeline tests
│   └── test_end_to_end_pipeline.py
├── conftest.py                 # Shared test fixtures (FastAPI TestClient, test DB)
└── pytest.ini                  # Root pytest configuration and marker definitions
```

### Running Tests by Category

```bash
# Run all tests (unit, integration, and e2e)
pytest

# Run only unit tests (fast, no DB or network required)
pytest backend/tests/unit/

# Run only API integration tests
pytest backend/tests/integration/

# Run only end-to-end pipeline tests
pytest backend/tests/e2e/
```

---

## 7. Offline Pipeline Metadata Import / Export



If you process a video offline on a GPU cluster (e.g. Google Colab, Kaggle GPU, or private server), you can export the results directly to the canonical format:

`POST /api/v1/videos/{video_id}/metadata/import` with a canonical JSON payload matching `CanonicalVideoMetadata`. This endpoint is admin/dev only: start the backend with `ENABLE_ADMIN_ENDPOINTS=1`, otherwise it returns `403 ADMIN_ENDPOINTS_DISABLED`.

See [api-documentation.md](./api-documentation.md#37-video-metadata-endpoints) for endpoint details.
