# ADR: Version 1 (v1) Pipeline Implementation and Model Selection

## Status

Accepted

## Context

The CS252 project (**"Prompt-Guided Navigation in Lecture Videos"**) requires an end-to-end, functional prototype (Version 1 / v1) that integrates both the **Offline Ingestion Pipeline** and the **Online Retrieval Pipeline**.

While [ADR: Pipeline Model I/O Specification](./pipeline-model-io-specification.md) established the abstract Pydantic contracts and coordinate systems for every stage, the engineering team now needs concrete decisions regarding:
1. Which concrete algorithms and machine learning models are adopted for the v1 baseline.
2. How to balance computational efficiency ("cheap" models running on commodity CPU/consumer GPU) with sufficient accuracy for proof-of-concept (PoC) demonstration and end-to-end automated testing.
3. How to resolve edge cases (e.g., slides with zero speech transcript and zero OCR text) to ensure vector indexers always receive valid inputs.
4. How to wire query parsing, lexical retrieval, dense retrieval, rank fusion, and visual verification so that the online retrieval pipeline is fully functional and adheres to the established architectural conventions.

---

### Computational Thinking Analysis

#### 1. Decomposition
The v1 system decomposes the dual pipelines into 10 concrete, pluggable operational modules:
* **Offline Ingestion Modules**:
  * **Module 1 (Slide Segmentation)**: Temporal cut detection and keyframe image extraction.
  * **Module 2 (Speech Recognition - ASR)**: Audio stream decoding and word-timestamped transcription.
  * **Module 3 (OCR & Formula Extraction)**: Text boundary detection, text recognition, and LaTeX formula de-rendering.
  * **Module 4 (Figure & Table Detection)**: Visual element layout analysis and bounding box classification.
  * **Module 5 (Dense Semantic Embedding)**: Text and visual representation mapped into a shared 384-dimensional metric space.
* **Online Retrieval Modules**:
  * **Module 6 (Prompt Intent Parsing)**: Natural language user query decomposed into topic, keywords, figure constraints, and visual attributes.
  * **Module 7 (Lexical Retrieval)**: Token-level keyword matching across OCR text and speech transcripts.
  * **Module 8 (Dense Vector Retrieval)**: Metric similarity search across slide embeddings via FAISS.
  * **Module 9 (Score Fusion & Ranker)**: Multimodal score aggregation with categorical visual figure boosting.
  * **Module 10 (Multi-modal Visual Verifier)**: Visual alignment verification with cloud VLM or offline perceptual fallback.

#### 2. Pattern Recognition
* **Decoupled Heavy Ingestion vs. Lightweight Sub-Second Search**: Heavy multimodal analysis (video decoding, ASR, OCR, layout detection) is performed once during offline ingestion. Ingestion outputs are persisted to SQLite, FAISS (`IndexFlatIP`), and BM25 index files. The online search pipeline is strictly read-only, retrieving and ranking results in under 500ms.
* **Zero-Cost Offline / CI Degradation**: High-quality cloud VLMs (e.g., Gemini 1.5/2.0 Flash) provide deep visual verification when API keys are available, but automated CI and offline test suites must never depend on external network access or paid credentials. A local perceptual verifier (`PerceptualVisualVerifier`) mirrors the exact contract and produces deterministic outputs.
* **Shared Embedding Space Invariance**: Both slide content during ingestion and user queries during search must be projected through the same dense embedder instance (`BaseDenseEmbedder`), ensuring that query vectors and slide vectors reside in an identical coordinate space with $L_2$-normalized unit lengths ($\|v\|_2 = 1.0$).
* **Synthetic Fallback Token Pattern**: Pure visual slides (e.g., diagrams or flowcharts without speaker audio or legible text) must not emit empty strings. Injecting synthetic descriptive tokens (`"Slide {index}: visual figure / diagram"`) guarantees non-zero embedding vectors and prevents index corruption.

#### 3. Abstraction
* **Polymorphic Pipeline Interfaces**: The orchestrator (`PipelineOrchestrator`) interacts only with abstract base classes (`BaseVisualSegmenter`, `BaseASREngine`, `BaseOCREngine`, `BaseFigureDetector`, `BaseDenseEmbedder`, `BaseIntentParser`, `BaseSearchEngine`, `BaseScoreFusionRanker`, `BaseVLMVerifier`).
* **Environment-Driven Dependency Injection**: Real heavy models and lightweight test doubles are toggled seamlessly through standardized environment variables (`USE_REAL_SEGMENTER`, `USE_REAL_ASR`, `USE_REAL_OCR`, `USE_REAL_EMBEDDER`, `USE_REAL_VERIFIER`) without modifying any application code.

#### 4. Algorithm Design
* **Concurrent Ingestion**: Video segmentation and audio transcription execute concurrently using `asyncio.gather`. Visual downstream stages (OCR and Figure Detection) process keyframes sequentially or in batch upon keyframe availability.
* **Reciprocal Rank Fusion with Categorical Bonus**: Scores from lexical retrieval and dense vector retrieval are aggregated. When a user query explicitly requests a visual figure (e.g., `"table of loss functions"`, `"architecture diagram"`), segments matching the requested figure type receive a multiplicative ranking boost ($score \times figure\_type\_boost$).

---

## Decision

We adopt the following concrete models, algorithms, and configuration hyperparameters for Version 1 (v1) of the platform:

### 1. Model Selection & Architecture Summary

| Module ID | Module Function | Concrete v1 Model / Engine | Dimensionality / Format | Hardware Target |
| :--- | :--- | :--- | :--- | :--- |
| **Module 1** | Slide Segmentation | **PySceneDetect** (`ContentDetector`) + **dHash64** | Normalized float timestamps, PNG | CPU (OpenCV) |
| **Module 2** | Speech Recognition | **faster-whisper** (`tiny.en` / `small.en`) via PyAV | TimedWordRecord (words + timestamps) | CPU (int8) / CUDA (float16) |
| **Module 3** | OCR & Formulas | **PaddleOCR / PP-StructureV3** (`ch_PP-OCRv4`) | OCRBlockRecord (normalized bboxes) | CPU / CUDA |
| **Module 4** | Figure & Layout | **PP-StructureV3** (`picodet_lcnet_x1_0_fgd_layout`) | FigureRecord (`[x1, y1, x2, y2]` in [0, 1]) | CPU / CUDA |
| **Module 5** | Dense Embedder | **sentence-transformers** (`all-MiniLM-L6-v2`) | 384-dimensional float32, $L_2$-normalized | CPU / CUDA |
| **Module 6** | Intent Parser | **DefaultIntentParser** (Regex & rule heuristics) | QuerySchema (topic, quotes, figure types) | CPU (<1ms) |
| **Module 7** | Lexical Retrieval | **BM25Okapi** (`rank-bm25`) | Token relevance score ($\ge 0.0$) | CPU (in-memory) |
| **Module 8** | Dense Retrieval | **FAISS** (`IndexFlatIP`) | Inner product similarity ($[-1.0, 1.0]$) | CPU (faiss-cpu) |
| **Module 9** | Score Fusion Ranker | **ReciprocalRankFusionRanker** + Figure Boost | CandidateRecord (confidence $\in [0.4, 0.99]$) | CPU (<5ms) |
| **Module 10** | Visual Verifier | **FastVLMVerifier** (Gemini Flash + Perceptual fallback) | VLMVerificationRecord (reason + adjusted conf) | Cloud API / Local CPU |

---

### 2. Hyperparameter Specifications & Rationale

#### Module 1: PySceneDetect & dHash Keyframe Selector
* `threshold: float = 8.0`: Content detector threshold for slide video scene transitions. Chosen because slides have abrupt, discrete transitions; a threshold of 8.0 reliably catches slide transitions without false triggers from presenter movement.
* `sample_fps: float = 2.0`: Decimates video decoding load by processing 2 frames per second rather than full 30/60 fps. Reduces CPU ingestion time by ~93% while ensuring slide changes lasting $>1$ second are never missed.
* `min_scene_len_sec: float = 2.0`: Minimum duration of a valid lecture slide segment. Suppresses momentary visual artifacts or rapid slide flipping.
* `phash_threshold: int = 10`: Hamming distance threshold on 64-bit perceptual difference hashes (`dHash64`) for keyframe de-duplication.

#### Module 2: faster-whisper ASR Engine
* `device: str = "cuda"` (fallback `"cpu"`): Hardware acceleration target. GPU access is routed via Docker Compose NVIDIA GPU device reservations. Automatically falls back to `cpu` with an operational warning if CUDA is not available.
* `model_size: str = "small.en"` (default fallback `tiny.en`): `small.en` (244M params, ~480MB) provides high English transcription accuracy with precise word-level timestamps, requiring ~1 GB VRAM in float16. `tiny.en` or `base.en` can be selected in resource-constrained environments.
* `compute_type: str = "float16"` (CUDA) / `"int8"` (CPU): 16-bit half precision on CUDA delivers maximum tensor core throughput ($\approx 0.05\times - 0.10\times$ Real-Time Factor); 8-bit quantization on CPU keeps memory under 1GB RAM.
* `beam_size: int = 1`: Greedy search (`beam_size=1`) is adopted as the primary default for maximum ingestion throughput ($2.5\times - 3.5\times$ faster than beam search) with minimal WER degradation on clean lecture audio. Configurable via `ASR_BEAM_SIZE` up to 5 or 10.
* `vad_filter: bool = True`: Silero Voice Activity Detection (VAD) is active by default to strip non-speech pauses and blackboard writing intervals, accelerating end-to-end ingestion by 25–40%.
* `container_runtime`: Enabled via Docker device reservations (`driver: nvidia`, `capabilities: [gpu]`) with PyTorch CUDA runtime libraries (`site-packages/torch/lib`) linked in `LD_LIBRARY_PATH`.

#### Module 3 & 4: PP-StructureV3 OCR & Layout Detector
* `det_model_dir: str = "ch_PP-OCRv4_det"`: Lightweight DBNet text detector operating on normalized slide images.
* `rec_model_dir: str = "ch_PP-OCRv4_rec"`: SVTR text recognition model with high multilingual and numeric accuracy.
* `layout_model: str = "picodet_lcnet_x1_0_fgd_layout"`: PicoDet lightweight layout model classifying diagrams, tables, figures, equations, and text paragraphs.
* `drop_score: float = 0.50`: Minimum recognition confidence threshold to filter out background visual noise.

#### Module 5: SentenceTransformerEmbedder
* `model_name: str = "all-MiniLM-L6-v2"`: 22.7M parameter transformer model with 384-dimensional output. Produces competitive sentence embeddings with minimal CPU latency (~15ms per slide).
* `dimension: int = 384`: Matches the FAISS index dimension configured in `SearchIndexManager`.
* `normalize_embeddings: bool = True`: Forces $L_2$ vector normalization ($\|v\|_2 = 1.0$), allowing FAISS `IndexFlatIP` (inner product) to compute exact cosine similarity without vector norm divisions during search.
* `batch_size: int = 32`: Batches slide text during bulk video ingestion.
* `fallback_text_template: str = "Slide {index}: {detected_figure_types}"`: Injected when a segment has zero OCR text and zero speech audio to ensure valid tokenization and non-zero embedding vectors.

#### Module 7: Lexical BM25 Retrieval Engine
* `k1: float = 1.5`: Term frequency saturation parameter.
* `b: float = 0.75`: Document length normalization factor. Standard Lucene/BM25 default for variable-length slide content.

#### Module 8: Dense Vector FAISS Engine
* `metric: MetricType = METRIC_INNER_PRODUCT`: Configured on `IndexFlatIP`. Equivalent to cosine distance for normalized vectors.
* `top_k: int = 10`: Default candidate pool size passed to score fusion.

#### Module 9: ReciprocalRankFusionRanker
* `dense_weight: float = 2.0`: Multiplier applied to normalized dense vector similarity scores relative to raw BM25 scores, reflecting dense embedding robustness to vocabulary mismatch.
* `figure_type_boost: float = 1.20` (**+20% bonus**): When `query_schema.figure_type` matches a detected figure in candidate segment's `figures_json` (e.g. user requested a table and the slide contains a table), the composite score is multiplied by 1.20.
* `min_confidence: float = 0.40`: Minimum confidence threshold required for a candidate to be emitted as a search hit.
* `max_results: int = 5`: Maximum final ranked search hits returned to the client.

#### Module 10: FastVLMVerifier & Perceptual Fallback
* `model_name: str = "gemini-1.5-flash"` (or `gemini-2.0-flash`): Sub-second visual grounding model used when `GEMINI_API_KEY` is present.
* `fallback: BaseVLMVerifier = PerceptualVisualVerifier`: Evaluates keyframe existence, keyword overlap ratio between query and slide contexts, and visual figure matching when running offline or without external API keys.

---

### 3. Orchestrator Convention Alignments

1. **Query Vector Generation**: In `backend/app/pipeline/orchestrator.py` (`execute_search`), the query vector must be generated by calling `await self.embedder.process(text=query_schema.topic or req.query, dimension=384)` rather than generating random vectors. This aligns query vectors directly with the slide embedding space stored in FAISS.
2. **Factory Wiring**: `PipelineOrchestrator` uses factory functions `get_default_embedder_stage()` and `get_default_verifier_stage()`, respecting environment flags `USE_REAL_EMBEDDER` and `USE_REAL_VERIFIER`.
3. **Empty Slide Fallback**: During ingestion, if `ocr_text` and `asr_transcript` are both empty, the orchestrator constructs descriptive text using detected figures: `f"Slide {seg.index}: visual figure / diagram"` or `f"Slide {seg.index}: {', '.join(fig_types)}"`.

---

## Consequences

### Positive Consequences
* **Deterministic & Offline Testable**: The entire pipeline can be tested locally and in CI in under 10 seconds without network connections, paid API tokens, or multi-gigabyte model downloads.
* **Low Latency & Low Resource Consumption**: `all-MiniLM-L6-v2` and `faster-whisper` (int8) run comfortably on commodity dual-core CPUs with $<2$ GB RAM overhead.
* **End-to-End Search Coherence**: Query vectors now directly match slide vectors in the FAISS index, eliminating random retrieval results and verifying real semantic matching.
* **High Pluggability**: Individual teammates can replace any single module (e.g. upgrading `all-MiniLM-L6-v2` to `bge-base-en-v1.5` or replacing `DefaultIntentParser` with an LLM parser) without altering adjacent modules or database schemas.

### Negative Consequences / Trade-offs
* **Unimodal Text Embedder for Module 5**: `all-MiniLM-L6-v2` operates on text. Purely visual slides rely on synthetic textual figure descriptions (`"Slide 3: table, chart"`) rather than native multi-modal image-patch embeddings (such as CLIP or SigLIP).
* **Dimensionality Lock**: The FAISS index is locked to 384 dimensions. If the team transitions to 768-d or 1024-d embeddings in v2, existing FAISS indices must be re-indexed.
* **Heuristic Offline Verification**: Without a live `GEMINI_API_KEY`, visual verification in Module 10 relies on perceptual lexical overlap and figure type verification rather than deep pixel reasoning.
