# ADR: Version 1 (v1) Pipeline Implementation and Model Selection

## Status

Accepted; amended 2026-11-25 to match the implemented models. Module 5 was superseded by
[ADR: Module 5 SigLIP 2 Multimodal Embedding](./module-5-siglip2-multimodal-embedding.md)
(text-only 384-d `all-MiniLM-L6-v2` → multimodal 768-d SigLIP 2); OCR uses PP-OCRv6 small models;
lexical retrieval uses BM25Plus. The tables below describe the current code.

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
  * **Module 5 (Dense Semantic Embedding)**: Text and visual representation mapped into a shared 768-dimensional SigLIP 2 metric space.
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
| **Module 1** | Slide Segmentation | **PySceneDetect** (`ContentDetector`) + **dHash64** | Float timestamps (s), JPEG keyframes | CPU (OpenCV / ffmpeg) |
| **Module 2** | Speech Recognition | **faster-whisper** (`small`, multilingual; `ASR_MODEL`) via PyAV | TimedWordRecord (words + timestamps) | CPU (int8) / CUDA (float16) |
| **Module 3** | OCR & Formulas | **PaddleOCR PP-StructureV3** (`PP-OCRv6_small_det`, `PP-OCRv6_small_rec`, `PP-FormulaNet_plus-S/L`) | OCRBlockRecord (normalized bboxes, LaTeX) | CPU / CUDA |
| **Module 4** | Figure & Layout | **PP-StructureV3** layout detection (pipeline default layout model; same inference as Module 3) | FigureRecord (`[x1, y1, x2, y2]` in [0, 1]) | CPU / CUDA |
| **Module 5** | Dense Embedder | **SigLIP 2** (`google/siglip2-base-patch16-224`) | 768-dimensional float32, $L_2$-normalized (text + keyframe) | CPU / CUDA |
| **Module 6** | Intent Parser | **DefaultIntentParser** (Regex & rule heuristics) | QuerySchema (topic, quotes, figure type, first/second half) | CPU (<1ms) |
| **Module 7** | Lexical Retrieval | **BM25Plus** (`rank-bm25`) | Token relevance score ($> 0.0$) | CPU (in-memory) |
| **Module 8** | Dense Retrieval | **FAISS** (`IndexFlatIP`) | Inner product similarity ($[-1.0, 1.0]$) | CPU (faiss-cpu) |
| **Module 9** | Score Fusion Ranker | **ReciprocalRankFusionRanker** + Figure Boost | CandidateRecord (confidence $\in [0.4, 0.99]$) | CPU (<5ms) |
| **Module 10** | Visual Verifier | **FastVLMVerifier** (Gemini model ladder via `google-genai`, batch verification; Perceptual fallback) | VLMVerificationRecord (reason + adjusted conf) | Cloud API / Local CPU |

---

### 2. Hyperparameter Specifications & Rationale

#### Module 1: PySceneDetect & dHash Keyframe Selector
* `threshold: float = 8.0`: Content detector threshold for slide video scene transitions. Chosen because slides have abrupt, discrete transitions; a threshold of 8.0 reliably catches slide transitions without false triggers from presenter movement.
* `sample_fps: float = 2.0`: Decimates video decoding load by processing 2 frames per second rather than full 30/60 fps. Reduces CPU ingestion time by ~93% while ensuring slide changes lasting $>1$ second are never missed.
* `min_scene_len_sec: float = 2.0`: Minimum duration of a valid lecture slide segment. Suppresses momentary visual artifacts or rapid slide flipping.
* `phash_threshold: int = 10`: Hamming distance threshold on 64-bit perceptual difference hashes (`dHash64`) for keyframe de-duplication.

#### Module 2: faster-whisper ASR Engine
* `device: str = "cuda"` (fallback `"cpu"`): Hardware acceleration target. GPU access is routed via Docker Compose NVIDIA GPU device reservations. Automatically falls back to `cpu` with an operational warning if CUDA is not available.
* `model_size: str = "small"` (`ASR_MODEL`): multilingual `small` (244M params, ~480MB) works with any `ASR_LANGUAGE` (default `en`) and gives precise word-level timestamps, requiring ~1 GB VRAM in float16. English-only variants (`small.en`, `base.en`, `tiny.en`) can be selected for English lectures or constrained hardware.
* `compute_type: str = "float16"` (CUDA) / `"int8"` (CPU): 16-bit half precision on CUDA delivers maximum tensor core throughput ($\approx 0.05\times - 0.10\times$ Real-Time Factor); 8-bit quantization on CPU keeps memory under 1GB RAM.
* `beam_size: int = 1`: Greedy search (`beam_size=1`) is adopted as the primary default for maximum ingestion throughput ($2.5\times - 3.5\times$ faster than beam search) with minimal WER degradation on clean lecture audio. Configurable via `ASR_BEAM_SIZE` up to 5 or 10.
* `vad_filter: bool = True`: Silero Voice Activity Detection (VAD) is active by default to strip non-speech pauses and blackboard writing intervals, accelerating end-to-end ingestion by 25–40%.
* `container_runtime`: Enabled via Docker device reservations (`driver: nvidia`, `capabilities: [gpu]`) with PyTorch CUDA runtime libraries (`site-packages/torch/lib`) linked in `LD_LIBRARY_PATH`.

#### Module 3 & 4: PP-StructureV3 OCR & Layout Detector
* `text_detection_model_name = "PP-OCRv6_small_det"` / `text_recognition_model_name = "PP-OCRv6_small_rec"`: small PP-OCRv6 detector and recognizer.
* `formula_recognition_model_name = "PP-FormulaNet_plus-{S|L}"` (`OCR_FORMULA_MODEL`, default `S`): LaTeX formula recognition.
* Layout: PP-StructureV3's default layout model; boxes labelled chart/table/image/figure/diagram/flowchart become `FigureRecord`s. Orientation, unwarping, seal and chart recognition are disabled.
* **One inference per keyframe**: the OCR and figure stages share a process-wide engine and a small LRU of parsed results; the orchestrator runs them back to back for each slide, so the figure stage always reuses the OCR stage's inference. Repeated slides (dHash within `OCR_REUSE_MAX_HAMMING` = 4 bits of an earlier OCR'd slide, the closest one winning) copy that slide's results without inference, so a slide shown again later (A → B → A) is not OCR'd twice.

#### Module 5: SigLIP2DenseEmbedder (see the Module 5 ADR)
* `model_name = "google/siglip2-base-patch16-224"` (`EMBEDDER_MODEL`), `dimension = 768` (`EMBEDDING_DIM`).
* Text vector: OCR-weighted mean (0.6 OCR + 0.4 ASR) when both texts exist; image vector from the keyframe; the slide embedding is the normalized mean of the two.
* $L_2$-normalized so FAISS `IndexFlatIP` computes cosine similarity. Old 384-d indices are rebuilt with `POST /videos/{id}/reindex` or `backend/scripts/reindex.py`.
* `fallback_text_template = "Slide {index}: {detected_figure_types}"`: used when a segment has no OCR or speech text.

#### Module 7: Lexical BM25Plus Retrieval Engine
* `BM25Plus` (`rank-bm25` defaults `k1 = 1.5`, `b = 0.75`, `delta = 1.0`): the `delta` floor avoids penalising very short slide documents. Text is tokenized by the shared `app/core/text_tokenizer.py` (stopwords and search-filler words removed, light plural stemming).

#### Module 8: Dense Vector FAISS Engine
* `metric: MetricType = METRIC_INNER_PRODUCT`: Configured on `IndexFlatIP`. Equivalent to cosine distance for normalized vectors.
* `top_k: int = 10`: Default candidate pool size passed to score fusion.

#### Module 9: ReciprocalRankFusionRanker
* `dense_weight: float = 2.0`: Multiplier applied to normalized dense vector similarity scores relative to raw BM25 scores, reflecting dense embedding robustness to vocabulary mismatch.
* Relevance gate, quoted on-screen text boost (×1.25), temporal filter and modality attribution: see `docs/pipeline-models-and-hyperparameters.md` (Module 9).
* `figure_type_boost: float = 1.20` (**+20% bonus**): When `query_schema.figure_type` matches a detected figure in candidate segment's `figures_json` (e.g. user requested a table and the slide contains a table), the composite score is multiplied by 1.20.
* `min_confidence: float = 0.40`: Minimum confidence threshold required for a candidate to be emitted as a search hit.
* `max_results: int = 5`: Maximum final ranked search hits returned to the client.

#### Module 10: FastVLMVerifier & Perceptual Fallback
* Model ladder `GEMINI_MODELS` (default `gemini-3.5-flash-lite, gemini-3.1-flash-lite, gemini-2.5-flash, gemini-3.5-flash`): tried in order when a model is out of quota, busy or retired, within `GEMINI_TIMEOUT_S` per call and `GEMINI_LADDER_BUDGET_S` overall; used when `GEMINI_API_KEY` is present. Candidates are verified in batches (`SEARCH_VERIFY_BATCH_SIZE`), for at most `SEARCH_MAX_VERIFY_ROUNDS` rounds.
* `fallback: BaseVLMVerifier = PerceptualVisualVerifier`: Evaluates keyframe existence, keyword overlap ratio between query and slide contexts, and visual figure matching when running offline or without external API keys.

---

### 3. Orchestrator Convention Alignments

1. **Query Vector Generation**: In `backend/app/pipeline/orchestrator.py` (`execute_search`), the query vector must be generated by calling `self.embedder.process(text=query_schema.topic or req.query, dimension=768)` (in a worker thread) rather than generating random vectors. This aligns query vectors directly with the slide embedding space stored in FAISS.
2. **Factory Wiring**: `PipelineOrchestrator` uses factory functions `get_default_embedder_stage()` and `get_default_verifier_stage()`, respecting environment flags `USE_REAL_EMBEDDER` and `USE_REAL_VERIFIER`.
3. **Empty Slide Fallback**: During ingestion, if `ocr_text` and `asr_transcript` are both empty, the orchestrator constructs descriptive text using detected figures: `f"Slide {seg.index}: visual figure / diagram"` or `f"Slide {seg.index}: {', '.join(fig_types)}"`.

---

## Consequences

### Positive Consequences
* **Deterministic & Offline Testable**: The entire pipeline can be tested locally and in CI in under 10 seconds without network connections, paid API tokens, or multi-gigabyte model downloads.
* **Resource Consumption**: `faster-whisper` (int8) runs on commodity CPUs; SigLIP 2 (~800 MB weights, ~45 s first load on CPU, preloaded at startup) and PP-StructureV3 are heavier and benefit from a GPU.
* **End-to-End Search Coherence**: Query vectors now directly match slide vectors in the FAISS index, eliminating random retrieval results and verifying real semantic matching.
* **High Pluggability**: Individual teammates can replace any single module (e.g. swapping the SigLIP 2 embedder for another model or replacing `DefaultIntentParser` with an LLM parser) without altering adjacent modules or database schemas.

### Negative Consequences / Trade-offs
* **Dimensionality Lock**: FAISS indices are tied to the embedder dimension (768). Changing the embedder requires re-indexing (`/reindex`); mismatched indices are detected and skipped by dense search until then.
* **Heuristic Offline Verification**: Without a live `GEMINI_API_KEY`, visual verification in Module 10 relies on perceptual lexical overlap and figure type verification rather than deep pixel reasoning.
