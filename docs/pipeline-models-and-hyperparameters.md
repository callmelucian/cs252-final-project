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
* **Implementation Class**: `PySceneDetectVisualSegmenter` (Fallback: `DefaultVisualSegmenter`)
* **Underlying Algorithm**: Content-aware visual thresholding via `scenedetect.detectors.ContentDetector`, combined with 64-bit difference hashing (`dHash64`) for keyframe selection.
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
| `model_size` | `ASR_MODEL` | `str` | `"small.en"` | `"tiny.en"`, `"base.en"`, `"small.en"`, `"medium.en"`, `"large-v3"` | `small.en` (244M parameters, ~480 MB) provides near-human accuracy on academic lecture English with precise word-level timestamps, requiring ~1 GB VRAM in float16. In ultra-constrained or rapid CPU testing, `"base.en"` or `"tiny.en"` can be substituted. |
| `compute_type` | *(dynamic)* | `str` | `"float16"` (CUDA) / `"int8"` (CPU) | `"float16"`, `"int8"`, `"float32"` | 16-bit half precision on CUDA delivers maximum throughput ($0.05\times - 0.10\times$ Real-Time Factor); 8-bit integer quantization on CPU reduces RAM footprint below 500 MB. |
| `beam_size` | `ASR_BEAM_SIZE` | `int` | `1` | `1` - `10` | Greedy search (`beam_size=1`) provides $2.5\times - 3.5\times$ faster transcription than beam search with virtually identical Word Error Rate (WER) on clear lecture audio. Configurable up to 5 or 10 if maximum beam search decoding is requested. |
| `vad_filter` | `ASR_VAD_FILTER` | `bool` | `True` (`1`) | `True`, `False` (`1`, `0`) | Silero Voice Activity Detection (VAD) preprocesses audio chunks, skipping non-speech pauses and blackboard writing intervals to reduce transcription time by 25–40%. |
| `language` | `ASR_LANGUAGE` | `str` | `"en"` | ISO-639-1 (`"en"`, `"auto"`, etc.) | Forces English transcription by default, bypassing language identification delay. |

* **Hardware & Latency**:
  - **CUDA (float16)**: RTF $\approx 0.05\times - 0.10\times$ ($\approx 3 - 6$ minutes for a 93-minute video on an NVIDIA RTX 3050 Laptop GPU).
  - **CPU (int8)**: RTF $\approx 0.35\times - 0.50\times$ on modern multi-core CPUs.
* **Docker Container Passthrough**: Enabled via `deploy.resources.reservations.devices` with driver `nvidia`, utilizing PyTorch's bundled CUDA runtime libraries mapped via `site-packages/torch/lib` in `LD_LIBRARY_PATH`.
* **Env Flags**: `USE_REAL_ASR=1`, `ASR_DEVICE=cuda`, `ASR_BEAM_SIZE=1`, `ASR_VAD_FILTER=1`

---

### Module 3: Optical Character Recognition (OCR) & Formula Engine
* **Implementation Class**: `PPStructureV3OCREngine` (Fallback: `DefaultOCREngine`)
* **Underlying Model**: PaddleOCR / PP-StructureV3 text detection (`ch_PP-OCRv4_det`) and SVTR text recognition (`ch_PP-OCRv4_rec`).
* **Input Contract**: `keyframe_image: Union[str, Path, np.ndarray]`
* **Output Contract**: `OCRResultRecord` (`full_text: str`, `blocks: List[OCRBlockRecord]`)

#### Hyperparameters
| Parameter | Type | Default | Allowed Values | Rationale for Default Choice |
| :--- | :--- | :--- | :--- | :--- |
| `drop_score` | `float` | `0.50` | `0.10` - `0.90` | Minimum text recognition confidence score. Text blocks below 0.50 confidence are discarded to eliminate false-positive detections from visual textures. |
| `det_db_thresh` | `float` | `0.30` | `0.10` - `0.60` | Binarization threshold for DBNet text boundary detection. |
| `det_db_box_thresh` | `float` | `0.60` | `0.30` - `0.80` | Minimum average pixel score inside candidate text bounding boxes. |

* **Hardware & Latency**: CPU / GPU. Uses process-level singleton caching (`_SHARED_PPSTRUCTURE_ENGINE`) to prevent repeated neural network reloading.
* **Env Flag**: `USE_REAL_OCR=1`

---

### Module 4: Visual Figure & Chart Detector / De-Renderer
* **Implementation Class**: `PPStructureV3FigureDetector` (Fallback: `DefaultFigureDetector`)
* **Underlying Model**: PP-StructureV3 PicoDet layout model (`picodet_lcnet_x1_0_fgd_layout`).
* **Input Contract**: `keyframe_image: Union[str, Path, np.ndarray]`
* **Output Contract**: `List[FigureRecord]` (`type: FigureType`, `bbox: [x1, y1, x2, y2]`, `confidence`, `table_data`)

#### Hyperparameters
| Parameter | Type | Default | Allowed Values | Rationale for Default Choice |
| :--- | :--- | :--- | :--- | :--- |
| `layout_threshold` | `float` | `0.50` | `0.20` - `0.80` | Minimum confidence score for layout bounding box classification (tables, charts, figures, equations). |
| `table_max_len` | `int` | `488` | `256` - `1024` | Maximum image side dimension resized for table structure de-rendering. |

* **Hardware & Latency**: Shared model weights with Module 3; adds $<30$ms per keyframe on CPU.
* **Env Flag**: `USE_REAL_OCR=1`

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
* **Underlying Algorithm**: Rule-based regex pattern extraction and keyword matching for topic extraction, quoted on-screen text, visual shapes, and figure types.
* **Input Contract**: `raw_prompt: str`
* **Output Contract**: `QuerySchema` (`raw_prompt`, `topic`, `on_screen_text`, `figure_type`, `visual_attrs`, `temporal`)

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
* **Underlying Algorithm**: Okapi BM25 (`rank-bm25` library) over combined slide text (`ocr_text` + `asr_transcript`).
* **Input Contract**: `query: str`, `video_id: str`, `top_k: int = 10`
* **Output Contract**: `List[ScoredCandidate]` (`segment_id: str`, `score: float`)

#### Hyperparameters
| Parameter | Type | Default | Allowed Values | Rationale for Default Choice |
| :--- | :--- | :--- | :--- | :--- |
| `k1` | `float` | `1.5` | `1.2` - `2.0` | Controls term frequency saturation. 1.5 is the standard information retrieval benchmark default. |
| `b` | `float` | `0.75` | `0.5` - `0.9` | Document length normalization penalty. 0.75 penalizes long transcript segments slightly while rewarding concise slide bullet matches. |
| `top_k` | `int` | `10` | `1` - `50` | Number of candidate segments retrieved for score fusion. |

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
* **Underlying Algorithm**: Modified Reciprocal Rank Fusion (RRF) with dense similarity scaling and visual figure type bonus.
* **Input Contract**: `lexical_scores: List[ScoredCandidate]`, `dense_scores: List[ScoredCandidate]`, `query_schema: QuerySchema`, `segment_figures_map: Optional[Dict[str, List[str]]]`
* **Output Contract**: `List[CandidateRecord]` (`segment_id: str`, `confidence: float`, `matched_modalities: List[SearchModality]`)

#### Hyperparameters
| Parameter | Type | Default | Allowed Values | Rationale for Default Choice |
| :--- | :--- | :--- | :--- | :--- |
| `dense_weight` | `float` | `2.0` | `1.0` - `4.0` | Multiplier applied to normalized dense vector similarity scores ($norm\_sim \times 2.0$) relative to raw BM25 scores, weighting semantic intent higher than exact keyword matches. |
| `figure_type_boost` | `float` | `1.20` | `1.00` - `2.00` | Multiplicative boost (+20%) applied to candidate score when the segment's detected figure types (`figures_json`) contain the figure type requested by `query_schema.figure_type`. |
| `min_confidence` | `float` | `0.40` | `0.0` - `1.0` | Minimum confidence score required to include a segment in the ranked candidate list. |
| `max_results` | `int` | `5` | `1` - `20` | Maximum candidate segments forwarded to the VLM verifier and returned to the client. |

#### Score Fusion Formula
For each candidate segment $s$:
$$S_{\text{raw}}(s) = \sum \text{BM25}(s) + 2.0 \cdot \max(0.0, \text{Sim}_{\text{dense}}(s))$$
If $s$ matches `query_schema.figure_type`:
$$S_{\text{boosted}}(s) = S_{\text{raw}}(s) \cdot figure\_type\_boost$$
Confidence score is normalized:
$$\text{confidence}(s) = \min\left(0.99, \max\left(0.40, \frac{S(s)}{\max_{s'} S(s')}\right)\right)$$

---

### Module 10: Vision-Language Model (VLM) Visual Verifier
* **Implementation Class**: `FastVLMVerifier` with fallback to `PerceptualVisualVerifier` (Base default: `DefaultVLMVerifier`)
* **Underlying Model**: Google Gemini 1.5/2.0 Flash API (when `GEMINI_API_KEY` is present) or local heuristic perceptual matcher (offline).
* **Input Contract**: `keyframe_image: Union[str, Path, bytes]`, `raw_prompt: str`, `ocr_context: str`, `asr_context: str`
* **Output Contract**: `VLMVerificationRecord` (`is_verified: bool`, `adjusted_confidence: float`, `reason: str`)

#### Dual-Mode Behavior
1. **Online Mode (`GEMINI_API_KEY` present)**:
   * Calls Gemini Flash with keyframe image and context text.
   * Model returns structured JSON: `{"is_verified": bool, "confidence": float, "reason": str}`.
   * Latency: ~400–800ms per candidate.
2. **Offline / Fallback Mode (`PerceptualVisualVerifier`)**:
   * Evaluates keyframe file existence and readability.
   * Computes lexical word overlap ratio between query tokens and `ocr_context` + `asr_context`.
   * Checks for visual cue keywords (e.g. `"diagram"`, `"table"`, `"graph"`).
   * Calculates `adjusted_confidence = min(0.98, max(0.40, base_confidence + overlap_ratio * 0.3))`.
   * Latency: $<2$ms, 0 external network requests.

* **Env Flag**: `USE_REAL_VERIFIER=1`

---

## 4. Hyperparameter Summary Cheat Sheet

| Module | Key Hyperparameter | Default | Tuning Guidance |
| :--- | :--- | :--- | :--- |
| **M1 Segmenter** | `threshold` | `8.0` | Increase to 12.0 for noisy webcam video; decrease to 5.0 for clean digital slide decks. |
| **M1 Segmenter** | `sample_fps` | `2.0` | Increase to 4.0 if slides change more frequently than every 2 seconds. |
| **M2 ASR** | `device` | `"cuda"` | Defaults to CUDA GPU acceleration with automatic fallback to CPU. |
| **M2 ASR** | `model_size` | `"small.en"` | Use `"tiny.en"` for low RAM ($<1$ GB); use `"base.en"` for moderate balance; use `"medium.en"` for technical vocabulary. |
| **M2 ASR** | `beam_size` | `1` | Greedy decoding (`1`) delivers $2.5\times - 3.5\times$ speedup; increase to `5` for beam search decoding. |
| **M2 ASR** | `vad_filter` | `True` | Silero VAD skips silence and blackboard pauses, accelerating transcription by 25–40%. |
| **M2 ASR** | `compute_type` | `"float16"` (CUDA) | Half-precision on CUDA ($\sim 1$ GB VRAM); uses `"int8"` quantization when running on CPU. |
| **M3 OCR** | `drop_score` | `0.50` | Lower to 0.30 if low-resolution video text is being dropped. |
| **M5 Embedder** | `model_name` | `"all-MiniLM-L6-v2"` | Fast 384-d text model. If changing to 768-d model (e.g. BGE), FAISS index must be recreated. |
| **M7 Lexical** | `k1` / `b` | `1.5` / `0.75` | Standard BM25 values; modify `b` towards 0.5 to reduce length penalty on long lectures. |
| **M9 Ranker** | `figure_type_boost` | `1.20` | Boost factor (+20%) for visual figure queries. Increase to 1.50 for strict visual search. |
| **M9 Ranker** | `dense_weight` | `2.0` | Balance between exact keyword match (BM25) and conceptual similarity (dense vectors). |
| **M9 Ranker** | `min_confidence`| `0.40` | Minimum score threshold for search hit results. |
| **M10 Verifier** | `model_name` | `GEMINI_MODEL` env (default `"gemini-3.8-flash"`) | Set `GEMINI_API_KEY` for a live YES/NO VLM verdict (google-genai SDK); perceptual fallback when no key, on API errors or on an unparseable answer. |
