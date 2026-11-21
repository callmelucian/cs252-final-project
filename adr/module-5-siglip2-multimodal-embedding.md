# ADR: Module 5 Transition to SigLIP 2 Multimodal Dense Embeddings (768-d)

## Status

Accepted

## Context

The CS252 project (**"Prompt-Guided Navigation in Lecture Videos"**) requires identifying relevant lecture slide segments based on multimodal user prompts.

In the initial Version 1 (v1) baseline ([ADR: Version 1 Pipeline Implementation and Model Selection](./v1-pipeline-implementation-and-model-selection.md)), Module 5 (Dense Semantic Embedding) employed **sentence-transformers** (`all-MiniLM-L6-v2`), generating 384-dimensional dense vectors strictly from concatenated OCR slide text and ASR speech transcripts.

However, during end-to-end integration and QA testing on actual lecture videos, several fundamental limitations emerged:
1. **Visual Semantic Blindness**: Lecture videos frequently contain slides dominated by non-textual visual content (architectural flowcharts, loss curves, geometric illustrations, neural network topologies, and diagrams). Relying exclusively on OCR extracts either empty or fragmented text tokens, leading to low semantic recall during dense search.
2. **Asymmetric Modality Representation**: While user queries often describe visual features (e.g., *"convolutional neural network diagram with 3 pooling stages"*, *"table comparing optimizer convergence"*), a text-only embedding model cannot cross-attend to visual keyframe features directly in the shared vector space.
3. **Emergence of Google SigLIP 2**: Google's **SigLIP 2** (`google/siglip2-base-patch16-224`) establishes a new state of the art for open-weights vision-language representation learning. SigLIP 2 maps text and visual images into a joint metric space of **768 dimensions**, trained with sigmoid cross-entropy loss that eliminates batch-size sensitivity and optimizes fine-grained visual-textual retrieval.

To significantly boost retrieval precision across visual-heavy lecture slides, the engineering team decided to upgrade Module 5 from a text-only 384-d embedder to a multimodal 768-d SigLIP 2 embedder.

---

### Computational Thinking Analysis

#### 1. Decomposition
The transition to multimodal joint embeddings decomposes Module 5 and its downstream retrieval dependencies into distinct, manageable sub-problems:
* **Input Modality Separation**:
  * **Text Stream**: Concatenated OCR markdown text (extracted by Module 3) and aligned ASR spoken transcript (extracted by Module 2).
  * **Visual Stream**: Keyframe image cropped at slide transition boundaries (extracted by Module 1).
* **Dual Feature Encoding**:
  * Visual encoding: Preprocessed keyframe image ($224 \times 224$ pixels, normalized) processed through the SigLIP 2 Vision Transformer (ViT) backbone (`model.get_image_features()`) into a 768-d float32 vector $\mathbf{v}_{\text{vis}}$.
  * Text encoding: Text tokens processed through the SigLIP 2 Text Transformer backbone (`model.get_text_features()`) into a 768-d float32 vector $\mathbf{v}_{\text{text}}$.
* **Multimodal Late Fusion**:
  * Combination of normalized visual and textual vectors into a single slide representation:
    $$\mathbf{v}_{\text{fused}} = \frac{1}{2}\left(\frac{\mathbf{v}_{\text{vis}}}{\|\mathbf{v}_{\text{vis}}\|_2} + \frac{\mathbf{v}_{\text{text}}}{\|\mathbf{v}_{\text{text}}\|_2}\right)$$
  * Final $L_2$-normalization to maintain unit sphere geometry:
    $$\mathbf{v}_{\text{final}} = \frac{\mathbf{v}_{\text{fused}}}{\|\mathbf{v}_{\text{fused}}\|_2}$$
* **Downstream Index & Retrieval Adaptation**:
  * FAISS Index: Upgraded metric index `IndexFlatIP(768)` for inner-product (cosine) search.
  * Ingestion Orchestrator: Dynamic dimension extraction from embedder stage contract.
  * Query Vector Projection: Search query embedded using the identical SigLIP 2 text encoder into 768-d space before FAISS similarity search.

#### 2. Pattern Recognition
* **Joint Metric Space Invariance**: For dense cosine retrieval ($\cos(\mathbf{q}, \mathbf{s}) = \mathbf{q} \cdot \mathbf{s}$ where $\|\mathbf{q}\|_2 = \|\mathbf{s}\|_2 = 1.0$) to succeed, query vectors $\mathbf{q}$ and slide vectors $\mathbf{s}$ must inhabit the exact same metric space. Using SigLIP 2 guarantees that queries (e.g., *"architecture diagram"*) naturally cluster near slide keyframes containing diagrams, even when the slide contains zero text tokens.
* **Graceful Degradation Pattern**: Real-world ingestion encounters heterogeneous slide types:
  * *Slide with image and text*: Both streams processed and fused ($(\mathbf{v}_{\text{vis}} + \mathbf{v}_{\text{text}})/2$, labeled `target='multimodal'`).
  * *Slide with image only (zero speech/OCR)*: Visual encoder only ($\mathbf{v}_{\text{vis}}$, labeled `target='visual'`).
  * *Query with text only*: Text encoder only ($\mathbf{v}_{\text{text}}$, labeled `target='text'`).
  * *Lightweight / CI / Offline mode*: When HuggingFace weights or PyTorch GPU are unavailable, the system transparently falls back to deterministic pseudo-random unit vectors (`DefaultDenseEmbedder`) of dimension 768, ensuring automated testing and CI pipelines run in seconds with zero external network downloads.
* **Dimension Incompatibility Pattern**: FAISS `IndexFlatIP` strictly enforces dimension equality. Loading a 384-d index with a 768-d query produces an immediate runtime crash. Migrating the storage layer requires inspecting index metadata, adopting or re-indexing stored vectors, and persisting the declared `embedding_dim`.

#### 3. Abstraction
* **Interface Polymorphism**: The pipeline orchestrator interacts solely with `BaseDenseEmbedder`:
  ```python
  class BaseDenseEmbedder(BasePipelineStage, ABC):
      @property
      def dimension(self) -> int:
          return 768

      @abstractmethod
      async def process(
          self,
          text: Optional[str] = None,
          image: Optional[Union[str, Path, np.ndarray, Any]] = None,
          dimension: int = 768,
      ) -> DenseEmbeddingRecord:
          pass
  ```
  Whether backed by `DefaultDenseEmbedder`, `SigLIP2DenseEmbedder`, or legacy `SentenceTransformerEmbedder`, caller code remains completely agnostic of the underlying model.
* **Environment-Driven Configuration**: Model selection and dimensionality are managed declaratively via environment variables:
  * `EMBEDDER_MODEL`: HuggingFace model path (default: `google/siglip2-base-patch16-224`).
  * `EMBEDDING_DIM`: Embedding vector dimension (default: `768`).
  * `USE_REAL_EMBEDDER`: Toggle between test double (`0`) and live model (`1`).

#### 4. Algorithm Design
* **Balanced Slide Representation Formulation & OCR-Weighted Chunk Pooling**:
  Let $T_{\text{ocr}}$ denote slide OCR text, $T_{\text{asr}}$ denote aligned speech transcript, and $I$ denote the keyframe image array. To overcome SigLIP 2's 64-token position embedding ceiling without losing context:
  1. $T_{\text{ocr}}$ and $T_{\text{asr}}$ are split into overlapping sliding-window chunks ($40$ words, $10$-word overlap).
  2. All chunks are encoded in batched forward passes and mean-pooled into $\mathbf{v}_{\text{ocr}}$ and $\mathbf{v}_{\text{asr}}$.
  3. Slide text is synthesized via OCR-weighted pooling ($60\%$ OCR slide keywords + $40\%$ ASR spoken commentary) to protect core slide vocabulary from spoken conversational dilution:
     $$\mathbf{v}_{\text{text}} = \text{Norm}\left(0.6 \cdot \mathbf{v}_{\text{ocr}} + 0.4 \cdot \mathbf{v}_{\text{asr}}\right)$$
  4. Slide multimodal fusion:
     $$\mathbf{e}_{\text{raw}} = \begin{cases} 
     \mathbf{v}_{\text{text}} & \text{if } I \text{ is None} \\
     \text{Norm}(\text{Enc}_{\text{vision}}(I)) & \text{if } T \text{ is empty/None} \\
     \text{Norm}\left(0.5 \cdot \mathbf{v}_{\text{text}} + 0.5 \cdot \text{Norm}(\text{Enc}_{\text{vision}}(I))\right) & \text{otherwise}
     \end{cases}$$
* **Dimension Adaptation Layer**:
  If a caller explicitly requests a different target dimension $d \ne 768$ (e.g. for ablation testing):
  * If $d < 768$: First $d$ dimensions are sliced and re-normalized.
  * If $d > 768$: Vector is zero-padded to $d$ dimensions and re-normalized.
* **Index Migration Algorithm**:
  Existing stored FAISS indices with legacy dimensions are scanned; if `embedding_dim != 768`, corpus texts are re-embedded, a new `IndexFlatIP(768)` is constructed, and `metadata.json` is atomically updated.

---

## Decision

We make the following technical decisions:

1. **Adopt Google SigLIP 2 as the Primary Dense Embedder**:
   * Model architecture: `google/siglip2-base-patch16-224` (Vision-Language Transformer, Base variant, patch size 16, $224 \times 224$ resolution).
   * Native embedding vector dimension: **768**.
   * Implementation class: `SigLIP2DenseEmbedder` in `backend/app/pipeline/ingestion/embedder.py`.

2. **System-Wide Embedding Dimensionality Upgrade (384 $\to$ 768)**:
   * **Core Storage**: `SearchIndexManager` defaults to `embedding_dim = 768`, constructing `faiss.IndexFlatIP(768)`.
   * **Orchestrator**: `PipelineOrchestrator` dynamically extracts `embedder.dimension` (768) during both offline ingestion (Stage 5) and online search (Step 2 query encoding).
   * **Retrieval Components**: `retrievers.py` uses dynamic default dimensionality matching the index.
   * **Schemas**: `DenseEmbeddingRecord` in `backend/app/schemas/pipeline.py` defaults to 768 dimensions and supports `target='multimodal'`.
   * **Services**: Mock embeddings in `backend/app/services/metadata_service.py` upgraded from 384-d to 768-d.

3. **Multimodal Keyframe Ingestion Pipeline Wiring**:
   * Stage 5 in `PipelineOrchestrator.run_ingestion` passes both `text=combined_text` and `image=keyframe_path` to the embedder stage, producing fused multimodal representations for every slide segment.

4. **Backward Compatibility & Graceful Degradation**:
   * `DefaultDenseEmbedder`: Parameterized with `dimension=768` (producing deterministic, normalized 768-d test vectors).
   * `SentenceTransformerEmbedder`: Preserved in `embedder.py` (384-d) for regression testing and legacy model support.
   * Existing on-disk indices in `backend/indices/` migrated to 768-d.

5. **Deployment & Dependency Configuration**:
   * `backend/requirements-ml.txt`: Explicitly specifies `torchvision` and `transformers>=4.49.0` (which natively includes `Siglip2Model` and `Siglip2Processor`).
   * `docker-compose.yml`, `.env.example`, `backend/.env.example`: Added `EMBEDDER_MODEL=google/siglip2-base-patch16-224` and `EMBEDDING_DIM=768`.

---

## Consequences

### Positive
* **Unified Multimodal Search**: Queries can retrieve slides based on visual structure (diagrams, flowcharts, architectures) even when spoken dialogue and OCR text are absent or minimal.
* **Higher Retrieval Precision**: SigLIP 2's sigmoid loss training provides superior fine-grained text-to-image alignment compared to older contrastive models.
* **Clean Abstraction & Fast CI**: Zero disruption to automated test suites. The updated test suite executes 73 passing tests in under 5 seconds using `DefaultDenseEmbedder(dimension=768)`.
* **Flexible Deployment**: Models auto-detect CUDA GPU acceleration if available, and gracefully fall back to CPU with int8/float32 inference.

### Trade-offs & Mitigations
* **Increased Vector Storage**: Moving from 384 to 768 float32 dimensions doubles vector memory per slide from $1.5\text{ KB}$ to $3.0\text{ KB}$. For a typical 50-slide lecture, total FAISS vector memory is $\sim 150\text{ KB}$, which is negligible on modern hardware.
* **Model Weight Footprint**: `siglip2-base-patch16-224` weights are $\sim 800\text{ MB}$ compared to `all-MiniLM-L6-v2` ($\sim 90\text{ MB}$). 
  * *Mitigation*: Cached globally in `_SIGLIP2_CACHE` singleton to prevent reloading across pipeline requests; containerized environments mount HF cache volume.
