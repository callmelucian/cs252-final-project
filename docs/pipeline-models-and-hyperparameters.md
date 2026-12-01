# Pipeline Models and Hyperparameters Reference Guide

This document provides a comprehensive reference for all machine learning models, algorithms, and hyperparameters currently active across the **Offline Ingestion Pipeline** and **Online Retrieval Pipeline** in Version 1 (v1) of the CS252 **"Prompt-Guided Navigation in Lecture Videos"** platform.

It accompanies [ADR: Pipeline Model I/O Specification](../adr/pipeline-model-io-specification.md) and [ADR: v1 Pipeline Implementation and Model Selection](../adr/v1-pipeline-implementation-and-model-selection.md).

---

## 1. Architectural Overview & Module Taxonomy

```mermaid
flowchart LR
    subgraph Offline["Offline Ingestion Pipeline"]
        M1["M1: Visual Segmenter<br/>(PySceneDetect + dHash64)"]
        M2["M2: Speech ASR<br/>(faster-whisper int8)"]
        M3["M3: OCR & Formula<br/>(PP-StructureV3)"]
        M4["M4: Figure Detector<br/>(PP-StructureV3 Layout)"]
        M5["M5: Dense Embedder<br/>(Google SigLIP 2 768-d)"]
        
        M1 --> M3 & M4
        M1 & M2 & M3 & M4 --> M5
    end

    subgraph Online["Online Retrieval Pipeline"]
        M6["M6: Intent Parser<br/>(Rule / Regex Heuristics)"]
        M7["M7: Lexical BM25<br/>(rank-bm25)"]
        M8["M8: Dense FAISS<br/>(IndexFlatIP)"]
        M9["M9: Rank Fusion<br/>(RRF + Figure Boost)"]
        M10["M10: Visual Verifier<br/>(Gemini Flash / Perceptual)"]
        
        M6 --> M7 & M8
        M7 & M8 --> M9
        M9 --> M10
    end
```

---

## 2. Ingestion Pipeline Modules (Offline)

### Module 1: Visual Slide Segmenter & Keyframe Extractor
* **Implementation Class**: `FastVisualSegmenter` (`SEGMENTER_BACKEND=fast`, default) and `PySceneDetectVisualSegmenter` (`SEGMENTER_BACKEND=pyscenedetect`; Fallback: `DefaultVisualSegmenter`)
* **Underlying Algorithm**: `FastVisualSegmenter` uses a 1-pass low-resolution (`320×180` grayscale) decode via `ffmpeg` pipe (OpenCV fallback), 4×4 spatial grid MAD (resistant to presenter webcam motion), stable keyframe selection, and single-open batch keyframe extraction with `dHash64`. `PySceneDetectVisualSegmenter` uses `scenedetect.detectors.ContentDetector` + `dHash64`.
* **Input Contract**: `video_path: Path`, `keyframe_dir: Path`, `video_id: str`
* **Output Contract**: `List[SegmentRecord]` (`index`, `start_time`, `end_time`, `keyframe_hash`, `keyframe_path`)

#### Hyperparameters
| Parameter | Type | Default | Allowed Values | Rationale for Default Choice |
| :--- | :--- | :--- | :--- | :--- |
| `threshold` | `float` | `8.0` | `2.0` - `30.0` | Slides have discrete, high-contrast visual transitions compared to natural film scenes. A threshold of 8.0 reliably identifies slide changes while ignoring minor presenter movements or cursor blinks. |
| `sample_fps` | `float` | `2.0` | `1.0` - `5.0` | Decimates video decoding load by sampling only 2 frames per second instead of 30/60 fps. Reduces CPU ingestion time by ~93% while ensuring slide changes lasting $>1$s are captured. |
| `min_scene_len_sec` | `float` | `2.0` | `1.0` - `10.0` | Filters out rapid slide transitions, animation steps, or transient artifacts lasting under 2 seconds. |
| `phash_threshold` | `int` | `10` | `0` - `64` | Hamming distance threshold for 64-bit difference hashes (`dHash64`). Hashes with distance $<10$ are treated as near-duplicate slides. |

* **Hardware & Latency**: CPU-only via OpenCV; processes a 60-minute video in ~45–75 seconds on modern quad-core CPUs.
* **Env Flag**: `USE_REAL_SEGMENTER=1`

---

### Module 2: Automated Speech Recognition (ASR) Engine
* **Implementation Class**: `FasterWhisperASREngine` (Fallback: `DefaultASREngine`)
* **Underlying Model**: `faster-whisper` (CTranslate2 implementation of OpenAI Whisper) with PyAV in-memory audio decoding and Silero VAD filtering.
* **Input Contract**: `video_path: Path`, `language: Optional[str] = "en"`
* **Output Contract**: `ASRResultRecord` (`full_transcript: str`, `words: List[TimedWordRecord]`)

#### Hyperparameters
| Parameter | Environment Variable | Type | Default | Allowed Values | Rationale for Default Choice |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `device` | `ASR_DEVICE` | `str` | `"cuda"` | `"cuda"`, `"cpu"` | Targets NVIDIA GPU hardware acceleration via CUDA. CTranslate2 utilizes cuBLAS and cuDNN tensor libraries with automatic and graceful fallback to `cpu` (`int8`) if CUDA is unavailable. |
| `model_size` | `ASR_MODEL` | `str` | `"distil-small.en"` when `ASR_LANGUAGE=en`, else `"small"` | `"tiny"`, `"base"`, `"small"`, `"medium"`, `"large-v3"`, `"distil-small.en"` and the English-only `*.en` variants | For English lectures the default is Distil-Whisper `distil-small.en` (166M parameters), about 2x faster than `small` on CPU with close English accuracy. Multilingual `small` (244M parameters, ~480 MB) works with any `ASR_LANGUAGE` and gives precise word-level timestamps, requiring ~1 GB VRAM in float16. For English-only lectures `small.en` is slightly more accurate; `base`/`tiny` for constrained hardware. |
| `compute_type` | *(dynamic)* | `str` | `"float16"` (CUDA) / `"int8"` (CPU) | `"float16"`, `"int8"`, `"float32"` | 16-bit half precision on CUDA delivers maximum throughput ($0.05\times - 0.10\times$ Real-Time Factor); 8-bit integer quantization on CPU reduces RAM footprint below 500 MB. |
| `beam_size` | `ASR_BEAM_SIZE` | `int` | `1` | `1` - `10` | Greedy search (`beam_size=1`) provides $2.5\times - 3.5\times$ faster transcription than beam search with virtually identical Word Error Rate (WER) on clear lecture audio. Configurable up to 5 or 10 if maximum beam search decoding is requested. |
| `vad_filter` | `ASR_VAD_FILTER` | `bool` | `True` (`1`) | `True`, `False` (`1`, `0`) | Silero Voice Activity Detection (VAD) preprocesses audio chunks, skipping non-speech pauses and blackboard writing intervals to reduce transcription time by 25–40%. |
| `language` | `ASR_LANGUAGE` | `str` | `"en"` | ISO-639-1 (`"en"`, `"auto"`, etc.) | Forces English transcription by default, bypassing language identification delay. |

* **Hardware & Latency**:
  - **CUDA (float16)**: RTF $\approx 0.05\times - 0.10\times$ ($\approx 3 - 6$ minutes for a 93-minute video on an NVIDIA RTX 3050 Laptop GPU).
  - **CPU (int8)**: RTF $\approx 0.35\times - 0.50\times$ on modern multi-core CPUs.
* **Docker Container Passthrough**: Enabled via `deploy.resources.reservations.devices` with driver `nvidia`, utilizing PyTorch's bundled CUDA runtime libraries mapped via `site-packages/torch/lib` in `LD_LIBRARY_PATH`.
* **Segment assignment**: words are assigned to the slide whose `[start_time, end_time]` contains their start; a slide with no words keeps an empty `asr_transcript` (it does not borrow other text).
* **Env Flags**: `USE_REAL_ASR=1`, `ASR_DEVICE=cuda`, `ASR_BEAM_SIZE=1`, `ASR_VAD_FILTER=1`

---

### Module 3: Optical Character Recognition (OCR) & Formula Engine
* **Implementation Class**: `PPStructureV3OCREngine` (Fallback: `DefaultOCREngine`)
* **Underlying Model**: PaddleOCR PP-StructureV3 with `PP-DocLayout_plus-L` (`OCR_LAYOUT_MODEL`), `PP-OCRv6_tiny_det/rec` (CPU) / `PP-OCRv6_small_det/rec` (CUDA), and `PP-FormulaNet_plus-S` / `-L` (`OCR_FORMULA_MODEL`).
* **Input Contract**: `keyframe_image: Union[str, Path, np.ndarray]`
* **Output Contract**: `OCRResultRecord` (`full_text: str`, `blocks: List[OCRBlockRecord]`); formula blocks carry `is_formula=True` and `latex`.

#### Configuration (set in `_PPStructureV3Singleton`)
| Parameter | Value | Note |
| :--- | :--- | :--- |
| `layout_detection_model_name` | `OCR_LAYOUT_MODEL` (`"PP-DocLayout_plus-L"`) | Accurate layout detection across slides, tables, and formulas (`-M`/`-S` available via env). |
| `text_detection_model_name` / `text_recognition_model_name` | `PP-OCRv6_{OCR_TEXT_TIER}_{det,rec}` (`tiny` on CPU, `small` on CUDA) | `tiny` is ~4× faster on CPU. |
| `formula_recognition_model_name` | `"PP-FormulaNet_plus-S"` | `OCR_FORMULA_MODEL=L` selects the large model. |
| `OCR_MAX_SIDE` / `text_det_limit_side_len` | `1280` / `736` (CPU) | Downscales keyframes in memory before OCR to fit 720p (long side ≤ 1280, short side ≤ 720), the size the OCR benchmark found loses no accuracy. |
| `device` | `OCR_DEVICE` (default `cuda`, CPU fallback) | |
| orientation / unwarping / textline orientation / seal / chart / table / region | disabled (`OCR_TABLE_RECOGNITION=0`, `OCR_REGION_DETECTION=0`) | Slides are upright; flat table text stays searchable without table structure overhead. |

* **Shared inference**: one process-wide engine (thread-locked) and a small LRU of parsed results keyed by keyframe path + mtime + `OCR_MAX_SIDE`. The orchestrator runs OCR and figure detection back to back for each slide, so Module 4 reuses Module 3's inference.
* **Repeated & incremental slides**: `plan_ocr_reuse` compares each slide's `dHash64` against all earlier canonical slides (`OCR_REUSE_MAX_HAMMING`, default `4`); incremental slide animations (`<= OCR_DIFF_MAX_RATIO`, default `0.18`) OCR only the changed crop.
* **Env Flags**: `USE_REAL_OCR=1`, `OCR_DEVICE`, `OCR_TEXT_TIER`, `OCR_LAYOUT_MODEL`, `OCR_MAX_SIDE`, `OCR_FORMULA_MODEL`, `OCR_TABLE_RECOGNITION`, `OCR_REGION_DETECTION`, `OCR_DIFF_MAX_RATIO`, `PADDLE_PDX_CACHE_HOME`

---

### Module 4: Visual Figure & Chart Detector
* **Implementation Class**: `PPStructureV3FigureDetector` (Fallback: `DefaultFigureDetector`)
* **Underlying Model**: the layout detection of the same PP-StructureV3 run as Module 3 (pipeline default layout model). Boxes labelled `chart`, `table`, `image`, `figure`, `diagram`, `flowchart` become `FigureRecord`s.
* **Input Contract**: `keyframe_image: Union[str, Path, np.ndarray]`
* **Output Contract**: `List[FigureRecord]` (`type: FigureType`, `bbox: [x1, y1, x2, y2]` normalized, `confidence`; `dominant_colors` and `table_data` are not filled)

* **Hardware & Latency**: no extra inference (cached result of Module 3).
* **Env Flag**: `USE_REAL_OCR=1`

#### Module 4 extension: team `chart_processor` (opt-in, `USE_CHART_PROCESSOR=1`)
* **Implementation Class**: `ChartProcessorFigureDetector` (`backend/app/pipeline/ingestion/chart_figures.py`), wrapping the detector above.
* **Layout model**: chart_processor's `YOLOLayoutDetector` with the DocLayNet YOLOv8n weights in `chart_processor/models/yolov8n_doclaynet.pt` (`Picture`/`Table` regions, `CHART_MIN_CONFIDENCE`, default `0.20`: DocLayNet is trained on documents and scores slide figures low). Its colour-blob heuristic is turned off once the real weights load (it marks coloured text and logos as charts).
* **Chart reading (optional)**: `CHART_EXTRACTOR_MODEL` = `qwen2-vl` (Qwen2-VL-2B), `smol-vlm` or `deplot` reads each region (title, axes, series, colours, summary). The text is stored on the figure (`subtype`, `title`, `description`) and added to the segment's index text, so chart content is keyword- and embedding-searchable and counts as slide (OCR) evidence. Weights load with `local_files_only`: download them into the Hugging Face cache first. **Without weights, chart_processor answers with canned demo charts; the backend detects that and indexes no text.**
* **Merging**: a chart_processor region overlapping a base figure (IoU ≥ 0.5) refines it (subtype, title, description); others are added.
* **Failure mode**: if chart_processor, `ultralytics` or the weights are missing, or detection raises, the base detector's figures are used unchanged (Settings → Server Pipeline shows the reason).
* **Hardware & Latency**: YOLOv8n on CPU, ~3 s for the first slide (model load), ~0.05 s per slide afterwards. A VLM adds seconds per detected chart on GPU, much more on CPU.
* **Install**: `pip install -r backend/requirements-chart.txt` (Docker: `INSTALL_CHART_PROCESSOR=1`; compose mounts `chart_processor/` read-only).

---

### Module 5: Dense Embedding Generator
* **Implementation Class**: `SigLIP2DenseEmbedder` (Fallback: `DefaultDenseEmbedder`, Legacy: `SentenceTransformerEmbedder`)
* **Underlying Model**: `google/siglip2-base-patch16-224`
* **Input Contract**: `text: Optional[str]`, `image: Optional[Union[str, Path, np.ndarray, Image.Image]]`, `dimension: int = 768`
* **Output Contract**: `DenseEmbeddingRecord` (`embedding: List[float]`, `dimension: 768`, `target: str` ['multimodal', 'text', 'visual'])

#### Hyperparameters
| Parameter | Type | Default | Allowed Values | Rationale for Default Choice |
| :--- | :--- | :--- | :--- | :--- |
| `model_name` | `str` | `"google/siglip2-base-patch16-224"` | HuggingFace SigLIP 2 or sentence-transformer model | Base Vision-Language Transformer (ViT + Text Transformer) with 768-d native joint representation. Trained with sigmoid loss, providing superior fine-grained text-to-slide visual retrieval. |
| `dimension` | `int` | `768` | `768` (or dynamic projection) | Strictly matches FAISS index configuration in `SearchIndexManager`. |
| `multimodal_fusion` | `str` | `"balanced"` | `"balanced"`, `"text_only"`, `"visual_only"` | Equal weighted late fusion: $\frac{1}{2}(\text{Norm}(\mathbf{v}_{\text{text}}) + \text{Norm}(\mathbf{v}_{\text{vis}}))$. Maintains balanced sensitivity across both visual figures and speech/OCR transcripts. |
| `text_chunk_strategy` | `str` | `"ocr_weighted_mean"` | `"ocr_weighted_mean"`, `"unweighted_mean"` | Splits text into 40-word sliding windows (10-word overlap) to respect 64-token limit with zero context loss. Weights OCR (60%) over ASR speech (40%) to prevent conversational dilution of technical slide vocabulary. |
| `normalize_embeddings` | `bool` | `True` | `True`, `False` | Computes $\|v\|_2 = 1.0$ unit vectors, allowing FAISS `IndexFlatIP` (inner product) to compute exact cosine similarity without division operations. |
| `batch_size` | `int` | `32` | `1` - `128` | Ingestion batch size for embedding text and keyframe slides concurrently. |
| `fallback_text` | `str` | `"Slide {index}: visual figure / diagram"` | Any valid string | Injected when a segment has zero OCR text and zero speech audio to ensure valid tokenization and non-zero embedding vectors. |

* **Hardware & Latency**: CPU / GPU. Generates 768-d multimodal embeddings in ~25–40ms per slide on CPU or ~5ms on CUDA GPU.
* **Env Flag**: `USE_REAL_EMBEDDER=1`

---

## 3. Retrieval Pipeline Modules (Online)

### Module 6: Prompt Intent Parser
* **Implementation Class**: `DefaultIntentParser` (Extensible to `FastLLMIntentParser`)
* **Underlying Algorithm**: Rule-based regex pattern extraction: quoted on-screen text, figure type keywords, and an explicit position constraint.
* **Input Contract**: `raw_prompt: str`
* **Output Contract**: `QuerySchema` (`raw_prompt`, `topic`, `on_screen_text`, `figure_type`, `temporal`)

#### Temporal constraint
`temporal` is `"first half"` or `"second half"`, set only by explicit phrases: "first/second/latter/last half (of the lecture)", "later/early in the lecture|video|talk|class|session", "towards/near/at the end", "at/near the beginning|start", "beginning/start of the lecture". The phrase is removed from `topic`. Retrieval keeps only segments whose midpoint lies in that half of their video (`PipelineOrchestrator._segments_in_half`).

#### Recognized Figure Types
* `FigureType.CHART`: Keywords: `"bar graph"`, `"chart"`, `"plot"`, `"histogram"`, `"graph"`
* `FigureType.DIAGRAM`: Keywords: `"diagram"`, `"flowchart"`, `"architecture"`, `"pipeline"`
* `FigureType.TABLE`: Keywords: `"table"`, `"matrix"`, `"rows"`, `"columns"`
* `FigureType.EQUATION`: Keywords: `"formula"`, `"equation"`, `"math"`, `"latex"`
* `FigureType.CODE`: Keywords: `"code"`, `"snippet"`, `"implementation"`, `"pseudocode"`
* `FigureType.IMAGE`: Keywords: `"image"`, `"photo"`, `"picture"`

* **Latency**: $<0.5$ms on CPU.

---

### Module 7: Lexical Retrieval Engine
* **Implementation Class**: `LexicalSearchEngine`
* **Underlying Algorithm**: **BM25Plus** (`rank-bm25`) over each segment's index text (OCR + formula words + ASR transcript, or a figure-type placeholder for text-less slides), tokenized by `app/core/text_tokenizer.py` (stopwords and search-filler words removed, light plural stemming).
* **Input Contract**: `query: str`, `video_id: str`, `top_k: int = 10`
* **Output Contract**: `List[ScoredCandidate]` (`segment_id: str`, `score: float`)

#### Hyperparameters
| Parameter | Type | Default | Allowed Values | Rationale for Default Choice |
| :--- | :--- | :--- | :--- | :--- |
| `k1` | `float` | `1.5` | `1.2` - `2.0` | Term frequency saturation (`rank-bm25` default). |
| `b` | `float` | `0.75` | `0.5` - `0.9` | Document length normalization (`rank-bm25` default). |
| `delta` | `float` | `1.0` | `0.5` - `1.5` | BM25Plus lower bound so very short slide documents are not over-penalized. |
| `top_k` | `int` | pool size | `1` - `50` | `SEARCH_VERIFY_BATCH_SIZE × SEARCH_MAX_VERIFY_ROUNDS` when verification is on, else `max_results`. |

* **Latency**: $<5$ms in-memory query across thousands of segments.

---

### Module 8: Dense Vector Retrieval Engine
* **Implementation Class**: `DenseVectorSearchEngine`
* **Underlying Algorithm**: FAISS `IndexFlatIP` (inner product on 768-d $L_2$-normalized vectors).
* **Input Contract**: `query_vector: np.ndarray` (768-d float32), `video_id: str`, `top_k: int = 10`
* **Output Contract**: `List[ScoredCandidate]` (`segment_id: str`, `score: float`)

#### Hyperparameters
| Parameter | Type | Default | Allowed Values | Rationale for Default Choice |
| :--- | :--- | :--- | :--- | :--- |
| `dimension` | `int` | `768` | `768` | Vector dimensionality matching Google SigLIP 2 (`google/siglip2-base-patch16-224`). |
| `metric` | `faiss.MetricType` | `METRIC_INNER_PRODUCT` | Inner Product | On $L_2$-normalized vectors ($\|v\|_2 = 1.0$), inner product is mathematically identical to cosine similarity: $\langle u, v \rangle = \cos(\theta)$. |
| `top_k` | `int` | `10` | `1` - `50` | Top dense vector candidates retrieved. |

* **Latency**: $<2$ms via FAISS C++ SIMD routines.

---

### Module 9: Multimodal Score Fusion & Candidate Ranker
* **Implementation Class**: `ReciprocalRankFusionRanker`
* **Underlying Algorithm**: score fusion with dense similarity scaling, a content-word relevance gate, figure-type and on-screen-text boosts, and per-source modality attribution.
* **Input Contract**: `lexical_scores`, `dense_scores`, `query_schema`, `segment_figures_map`, `segment_texts_map`, `segment_ocr_map`, `segment_formula_map`, `segment_asr_map`
* **Output Contract**: `List[CandidateRecord]` (`segment_id: str`, `confidence: float`, `matched_modalities: List[SearchModality]`)

#### Hyperparameters
| Parameter | Env | Default | Rationale |
| :--- | :--- | :--- | :--- |
| `dense_weight` | – | `2.0` | Dense cosine is multiplied by 2.0 relative to raw BM25 scores. |
| `figure_type_boost` | – | `1.20` | Applied when the segment's figures contain `query_schema.figure_type` (boost only; there is no hard figure filter). |
| `on_screen_text_boost` | – | `1.25` | Applied when the segment's OCR contains the quoted `on_screen_text` phrase (normalized tokens). |
| `MIN_TERM_COVERAGE` | – | `0.5` | Relevance gate: share of the query's content terms that must occur in the segment's text. |
| `MIN_MATCHED_TERMS` | – | `2` | … and at least `min(2, #terms)` matched terms. |
| `dense_min_cosine` | `RANKER_DENSE_MIN_COSINE` | `0.60` | A segment with dense cosine ≥ this passes the gate on similarity alone (to be recalibrated on real SigLIP2 scores). |
| `MIN_ABSOLUTE_SCORE` | – | `0.30` | If the best fused score is below this, nothing is returned. |
| `min_confidence` | request | `0.40` | Minimum confidence for a candidate. |

#### Relevance gate
Query content terms come from `query_schema.topic` (the prompt minus parsed constraints). A candidate is kept if any holds:
1. coverage ≥ `MIN_TERM_COVERAGE` and matched ≥ `min(MIN_MATCHED_TERMS, #terms)` against its text (OCR + formulas + ASR + figure types);
2. dense cosine ≥ `RANKER_DENSE_MIN_COSINE`;
3. the requested figure type is present and ≥ 1 term matches;
4. its OCR contains the quoted on-screen text.

#### Modality attribution
* `ocr`: a lexical hit whose slide text (OCR + formula words) shares a query content term, or an on-screen-text match.
* `asr`: a lexical hit whose speech transcript shares a query content term (shown as "Audio").
* `visual`: any dense hit or figure-type match.

Output order is always `ocr, asr, visual`.

#### Score Fusion Formula
For each candidate segment $s$:
$$S(s) = \sum \text{BM25}(s) + 2.0 \cdot \max(0.0, \text{Sim}_{\text{dense}}(s))$$
multiplied by 1.20 for a figure-type match and by 1.25 for an on-screen-text match. With $M = \max_{s'} S(s')$ over the candidates that pass the gate:
$$\text{conf\_scale} = \min(1.0, M), \qquad \text{confidence}(s) = \min\left(0.99, \frac{S(s)}{M} \cdot \text{conf\_scale}\right)$$
Candidates below `min_confidence` are dropped. After verification the final confidence is the mean of this value and the verifier's `adjusted_confidence`.

---

### Module 10: Vision-Language Model (VLM) Visual Verifier
* **Implementation Class**: `FastVLMVerifier` with fallback to `PerceptualVisualVerifier` (Base default: `DefaultVLMVerifier`)
* **Underlying Model**: Google Gemini via the `google-genai` SDK (when `GEMINI_API_KEY`/`GOOGLE_API_KEY` is set) or the local perceptual matcher.
* **Input Contract**: one batch of `VerificationItem`s (keyframe image, OCR context, ASR context) + the raw prompt
* **Output Contract**: one `VLMVerificationRecord` (`is_verified`, `adjusted_confidence`, `reason`) per item

#### Online mode
* **Batch verification**: each round sends up to `SEARCH_VERIFY_BATCH_SIZE` (default 10, never fewer than `max_results`) ranked candidates in **one** Gemini request. If none is verified, the next batch is tried, for at most `SEARCH_MAX_VERIFY_ROUNDS` (default 2) rounds.
* **Model ladder**: `GEMINI_MODELS` (default `gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-2.5-flash, gemini-3.5-flash`; `GEMINI_MODEL` pins the first rung when `GEMINI_MODELS` is unset). On 429 (quota), 503/504 (busy), 404 (retired) or errors the next model is tried.
* **Cooldowns**: a model that returned 429 is skipped until the suggested retry delay; 503/504 for `GEMINI_BUSY_COOLDOWN_S` (default 60 s); 404 for an hour. Shared across the process.
* **Time limits**: `GEMINI_TIMEOUT_S` (default 20 s) per request, `GEMINI_LADDER_BUDGET_S` (default 45 s) for the whole ladder. The frontend allows 90 s per search.
* When every model fails, the batch goes to the perceptual fallback.

#### Offline / fallback mode (`PerceptualVisualVerifier`)
* Rejects candidates with zero content-word overlap between the query and the OCR/ASR context (the mock `DefaultVLMVerifier`, used with `USE_REAL_VERIFIER=0`, applies the same rejection and approves the rest).
* Otherwise scores keyword overlap and visual cue words; latency $<2$ms, no network.

* **Env Flag**: `USE_REAL_VERIFIER=1`

---

## 4. Hyperparameter Summary Cheat Sheet

| Module | Key Hyperparameter | Default | Tuning Guidance |
| :--- | :--- | :--- | :--- |
| **M1 Segmenter** | `threshold` | `8.0` | Increase to 12.0 for noisy webcam video; decrease to 5.0 for clean digital slide decks. |
| **M1 Segmenter** | `sample_fps` | `2.0` | Increase to 4.0 if slides change more frequently than every 2 seconds. |
| **M2 ASR** | `device` | `"cuda"` | Defaults to CUDA GPU acceleration with automatic fallback to CPU. |
| **M2 ASR** | `model_size` | `"small"` | Multilingual; `"small.en"` for English-only lectures, `"tiny"`/`"base"` for low RAM, `"medium"` for technical vocabulary. |
| **M2 ASR** | `beam_size` | `1` | Greedy decoding (`1`) delivers $2.5\times - 3.5\times$ speedup; increase to `5` for beam search decoding. |
| **M2 ASR** | `vad_filter` | `True` | Silero VAD skips silence and blackboard pauses, accelerating transcription by 25–40%. |
| **M2 ASR** | `compute_type` | `"float16"` (CUDA) | Half-precision on CUDA ($\sim 1$ GB VRAM); uses `"int8"` quantization when running on CPU. |
| **M3 OCR** | `OCR_TEXT_TIER` / `OCR_LAYOUT_MODEL` | `"tiny"` / `"PP-DocLayout_plus-L"` (CPU) | Use `"small"` / `"PP-DocLayout_plus-L"` on CUDA GPU. |
| **M3 OCR** | `OCR_FORMULA_MODEL` | `"S"` | `"L"` for harder formulas (slower). Models: `PP-FormulaNet_plus-S/L`. |
| **M3 OCR** | `OCR_REUSE_MAX_HAMMING` / `OCR_DIFF_MAX_RATIO` | `4` / `0.18` | Global `dHash64` reuse bits / incremental crop OCR ratio; `0` or negative disables. |
| **M5 Embedder** | `model_name` | `"google/siglip2-base-patch16-224"` | SigLIP 2, 768-d text + image. Changing the model/dimension requires `/reindex`. |
| **M7 Lexical** | `k1` / `b` / `delta` | `1.5` / `0.75` / `1.0` | BM25Plus (`rank-bm25` defaults). |
| **M9 Ranker** | `MIN_TERM_COVERAGE` / `RANKER_DENSE_MIN_COSINE` | `0.5` / `0.60` | Relevance gate; recalibrate the cosine with real SigLIP2 scores. |
| **M9 Ranker** | `on_screen_text_boost` | `1.25` | Boost for quoted on-screen text found in OCR. |
| **M9 Ranker** | `figure_type_boost` | `1.20` | Boost factor (+20%) for visual figure queries. Increase to 1.50 for strict visual search. |
| **M9 Ranker** | `dense_weight` | `2.0` | Balance between exact keyword match (BM25) and conceptual similarity (dense vectors). |
| **M9 Ranker** | `min_confidence`| `0.40` | Minimum score threshold for search hit results. |
| **M10 Verifier** | `GEMINI_MODELS` | `gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-2.5-flash,gemini-3.5-flash` | Model ladder; set `GEMINI_API_KEY` for live verification, perceptual fallback otherwise. |
| **M10 Verifier** | `SEARCH_VERIFY_BATCH_SIZE` / `SEARCH_MAX_VERIFY_ROUNDS` | `10` / `2` | Candidates per Gemini request / max rounds. |
| **M10 Verifier** | `GEMINI_TIMEOUT_S` / `GEMINI_LADDER_BUDGET_S` / `GEMINI_BUSY_COOLDOWN_S` | `20` / `45` / `60` | Per-request cap / whole-ladder budget / skip time for busy models. |
