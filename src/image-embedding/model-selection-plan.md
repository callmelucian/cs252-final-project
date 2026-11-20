# Image Embedding Model Selection Plan (v1, for review)

> Scope: the `figure_vecs` and `keyframe_vec` fields of `Segment` (see `docs/current-project-proposal.md` §4.3 and `docs/features-specification.md` §2.4).
> Priorities: **quality first**, then whether we can run it. Content: figures in slide lectures (e.g. a labelled heart diagram in biology), chalkboards later.
> Out of scope: slide text, charts/graph understanding (other modules). OCR is assumed to return good text with boxes.
> Research date: 2026-11-06. *(est.)* marks my own estimates. Every other number comes from a linked source.

## 0. What the module must do

**Job:** a student types *"the diagram of the heart with the left ventricle labelled"* or *"the photo of a mitochondrion"*. We must find the slide where that figure appears. This is **text → figure retrieval**.

**Input per segment** (from upstream modules):
- The keyframe.
- Figure boxes from the layout step (type `image` / `diagram`). *Needs confirming: does the OCR module's layout model expose these boxes, or does someone else own figure detection?*
- OCR words that fall inside or right next to each figure box. These are the figure's **labels** ("aorta", "left ventricle") and its caption.

**Output per segment:** one vector per figure crop (`figure_vecs`) and one for the whole keyframe (`keyframe_vec`). Same model for both.

**How labels are used.** Three options. The first two are cheap and we should benchmark both:

| Variant | What gets embedded | Pros | Cons |
|---|---|---|---|
| **V1 Image only** | Figure crop | Pure visual match. Labels still searchable through the OCR text index, scores fused later | Can't learn that the picture and its labels belong together |
| **V2 Image + labels (fused)** | Crop + `"Figure labels: aorta, left ventricle, ..."` in one input | One vector that knows both the picture and its labels. Only VLM-based embedders (E1–E3 below) take mixed input | Label text may dominate the vector |
| V3 Caption, then text-embed | A VLM writes a description using the labels, then a text embedder embeds it | Often best for descriptive queries | Needs a generative VLM on every figure. Overlaps the optional VLM verify step. **Not in v1** |

## 1. One constraint that drives the choice: the query encoder

Every query is embedded **at search time, on our CPU server**, by the same model that built the index. So:
1. **The offline model's text side must also run on CPU per query.** For an 8B model that is a 16 GB (FP16) or ~5 GB (Q4) load just to embed a 15-word query *(est. 0.5–2 s per query on a laptop CPU)*. For a 2–4B model it is fine.
2. **Different models on the two tracks means two vector spaces.** Corpus vectors and upload vectors can't be compared directly. A search over "corpus + my uploads" would embed the query twice and merge the two ranked lists (e.g. reciprocal rank fusion). That works, but one model on both tracks is simpler and gives a clean report line: *"the online track runs the same model on CPU"*, the same story as the OCR plan.

## 2. Candidates: offline track (Kaggle 2x T4, 16 GB each, FP16 only, no BF16, no FlashAttention)

MMEB-v2 *Image* is the closest public benchmark (classification, VQA, retrieval, grounding on natural images). It is **not** lecture figures, so it only shortlists. Our own test (§5) decides.

| ID | Model | Size | MMEB-v2 Image (Image RET) | Released | License | **Quality** | **Feasibility** |
|---|---|---|---|---|---|---|---|
| **E1** | WeMM-Embedding-2B (Tencent, Qwen3.5-2B base) | ~3B params on disk | **79.6** (RET n/a) | Aug 2026 | Apache-2.0 | ★★★ | ★★ |
| **E2** | WeMM-Embedding-4B | 4B | **80.8** | Aug 2026 | Apache-2.0 | ★★★ | ★★ |
| **E3** | Qwen3-VL-Embedding-2B | 2B, 2048-d (MRL 64–2048) | 75.0 (74.8) | Jan 2026 | Apache-2.0 | ★★☆ | ★★★ |
| E4 | Qwen3-VL-Embedding-8B | 8B, 4096-d | 80.1 (80.2) | Jan 2026 | Apache-2.0 | ★★★ | ★ |
| **E5** | SigLIP 2 so400m (dual encoder, CLIP-style) | 0.4B | Not on MMEB-v2. Strong zero-shot retrieval on natural images | Feb 2025 | Apache-2.0 | ★★ | ★★★ |

**Notes per candidate**
- **E1 WeMM-2B.** Same image score as Qwen's 8B at a third of the size. Takes text + image in one input (V2). **Risks:** only ~3 months old, little outside validation. Its Qwen3.5 base uses hybrid Gated-DeltaNet layers, and I found no report of these running on T4 (sm75). Qwen models trained in BF16 are known to hit NaNs in FP16. The 3B weights fit one T4 in FP32 (~12 GB), so FP32 is the fallback *(est.)*. Pins `transformers==5.2.0`.
- **E2 WeMM-4B.** +1.2 over E1. FP16 ~8 GB fits a T4, FP32 does not. Same arch risks as E1. On CPU at query time it is about twice E1's cost.
- **E3 Qwen3-VL-Embedding-2B.** 4.6 points below E1 on the shortlist benchmark, but the most mature option: SentenceTransformers support, task instructions (+1–5% reported), community GGUF builds. Standard attention, so no T4 kernel risk. FP32 ~8 GB fits a T4.
- **E4 Qwen3-VL-Embedding-8B.** No better than E2 on images, but 16 GB in FP16 does not fit a T4 with activations. Needs 8-bit loading or two GPUs, and is heavy as a CPU query encoder (§1). **Not recommended.**
- **E5 SigLIP 2.** Fast, robust in FP16, easy on CPU. But a CLIP-style text tower handles short captions, not "diagram of X with Y labelled", and it can't take labels as input (V1 only). Use it as the **baseline** for the report, not the production model.

**Throughput** *(est.)*: about 40 unique slides per lecture and 1–2 figures each, so ~50–100 crops + 40 keyframes. A 2–4B embedder runs at ~0.1–0.5 s per crop on a T4, so a few hundred lectures finish in about an hour on 2 GPUs. **Compute is not the bottleneck; memory, FP16 stability and query-time cost are.**

**Not chosen:**
- WeMM-9B (81.9): too big for T4 FP16, and only +1.1 over E2.
- Ovis-Embedding (claims MMEB-v2 SOTA, Sep 2026): no confirmed released weights.
- jina-embeddings-v5-omni: weights non-commercial by default, and no clear lead on images.
- ColPali / ColQwen-style multi-vector models: built for text-heavy page retrieval, which OCR already covers. Storage is heavy.
- Gemini Embedding 2, Voyage Multimodal 3.5: API only. Sends user frames to a third party, as with OCR option O3.
- DINOv3: no text tower, so no text queries. BiomedCLIP: one domain only, but our corpus spans subjects.

## 3. Candidates: online track (CPU, laptop/server)

| ID | Approach | Quality | Speed per crop *(est.)* | **Quality** | **Feasibility** |
|---|---|---|---|---|---|
| **C1** | **Same model as offline: E3 Qwen3-VL-Embedding-2B** on CPU (FP32 `transformers`, or GGUF Q8 via llama.cpp) | Same as offline; Q8 ≈ lossless *(est.)* | 2–6 s; ~5–10 min per lecture as a background job | ★★☆ | ★★ (llama.cpp has an open Windows CPU crash report for embedding mode, issue #18910; FP32 `transformers` is the safe path, ~8 GB RAM) |
| **C2** | **Same model as offline: E1 WeMM-2B** on CPU FP32 | Same as offline | 3–10 s; Gated-DeltaNet falls back to slow PyTorch on CPU *(est.)* | ★★★ | ★ (unverified, ~12 GB RAM) |
| **C3** | EmbeddingGemma 2 (Google, Oct 2026, 740M; drop the audio encoder → ~440M) | MMEB-v2 Image 57.3, far below E1/E3. 768-d, 256-d ~lossless | 0.2–0.6 s | ★★ | ★★★ (FP32 on CPU; **never FP16**, card warns of silent NaNs) |
| C4 | SigLIP 2 so400m, ONNX | Baseline level | 0.3–1 s | ★★ | ★★★ |

**Judgement:** C1 is the safest high-quality choice. C2 is the best *if* WeMM runs acceptably on CPU. C3/C4 give up a lot of quality for speed, and speed is not our problem at ~100 crops per lecture.

## 4. Pairings to choose from

| Pairing | Offline | Online | Shared vector space | Quality | Feasibility |
|---|---|---|---|---|---|
| **P1 (my pick if E1 passes)** | E1 WeMM-2B | E1 on CPU (C2) | Yes | ★★★ | ★★ |
| **P2 (safe pick)** | E3 Qwen3-VL-Emb-2B | E3 on CPU (C1) | Yes | ★★☆ | ★★★ |
| P3 (max offline quality) | E2 WeMM-4B | E3 or E1 on CPU | No: two indexes + rank fusion; query encoded twice | ★★★ corpus / ★★☆ uploads | ★★ |

## 5. Validation before you choose

1. **Build a small lecture-figure test set** (~1.5 h of team time): ~80 figure crops from real slides (biology, chemistry, CS diagrams, photos) with their OCR labels, and ~150 text queries written by the team in the style of the proposal's prompts. Include near-misses (two different heart diagrams). Ground truth = the crop(s) that match.
2. **Offline bake-off in one Kaggle commit run:** E1 on GPU 0, E3 on GPU 1, then E2 and E5. Each in V1 (image only) and V2 (image + labels). Metrics: Recall@1/5, MRR, s/crop, NaN check on every vector. *Claude: write the notebook. You: run once.*
3. **CPU test on a team laptop:** C1 and C2 on the same set: s/crop, peak RAM, and **query-encoding latency**, plus the score drop against the GPU run.
4. **Decision rule:** take P1 if E1 beats E3 by ≥ 3 points Recall@5 on our set, runs on T4 without NaNs, and runs on CPU at ≤ 10 s/crop and ≤ 1 s/query. Else P2. Take P3 only if E2 beats both 2B models by ≥ 3 points.
5. **Chalkboards (later):** add ~20 board crops to the set once the layout step can box drawings on boards.

## 6. Kaggle notebook (same hardening as the OCR plan §3)
- Run full jobs as "Save & Run All (Commit)". One worker process per GPU (`CUDA_VISIBLE_DEVICES=0` / `=1`), shards split by crop index.
- Load in FP16 first; on any NaN/Inf, reload that model in FP32 and log it. Assert every vector is finite and L2-normalized before writing.
- Per-batch timeout, global deadline at ~10 h, outputs saved in `finally:`.
- Input: a Kaggle Dataset of crops + `crops.jsonl` (`segment_id`, `crop_id`, `bbox`, `labels`). Output: `vectors.npy` (float16) + `meta.parquet` with `embed_model_id`, `model_revision`, `variant` (V1/V2), `dim`. Storing the model id lets the app refuse to compare vectors from different models.

## 7. Questions for you
1. **Figure boxes:** does the OCR module's layout step output image/diagram boxes we can crop, or does figure detection need its own owner?
2. **Server for query time:** how much RAM/CPU will the app server have? This decides whether E2/E1 are OK as query encoders.
3. **Vector store:** FAISS or Qdrant (the API ADR mentions both)? E1/E3 vectors are 2048-d but can be cut to 512–1024 with MRL; I'd test 1024.

## Sources
- Qwen3-VL-Embedding model card: https://huggingface.co/Qwen/Qwen3-VL-Embedding-2B · paper: https://arxiv.org/pdf/2601.04720 · 8B: https://huggingface.co/qwen/qwen3-vl-embedding-8b
- llama.cpp Windows CPU embedding crash: https://github.com/ggml-org/llama.cpp/issues/18910
- WeMM-Embedding: https://arxiv.org/pdf/2608.24053 · https://github.com/Tencent/WeMM-Embedding · https://huggingface.co/tencent/WeMM-Embedding-2B
- EmbeddingGemma 2: https://huggingface.co/google/embeddinggemma-2 · https://blog.google/innovation-and-ai/technology/developers-tools/embeddinggemma-2/ · https://arxiv.org/pdf/2610.37364 · dimension notes: https://cellcog.ai/blog/embeddinggemma-2/
- SigLIP 2: https://arxiv.org/pdf/2502.14786 · ONNX export: https://huggingface.co/onnx-community/siglip2-so400m-patch16-256-ONNX
- Ovis-Embedding: https://arxiv.org/pdf/2609.25165
- Model roundups (secondary): https://www.edenai.co/post/best-multimodal-embeddings-apis · https://mixpeek.com/curated-lists/best-embedding-models
- Qwen FP16-on-T4 issues: https://arxiv.org/pdf/2603.13893 · https://huggingface.co/datasets/hakari-bench/results/discussions/18 · https://friendli.ai/models/rikunarita/Qwen3.5-2B-Base-FP16
- Gated DeltaNet in Qwen3.5: https://inferencex.semianalysis.com/glossary/gated-deltanet · https://docs.vllm.ai/en/latest/api/vllm/model_executor/layers/mamba/gdn_linear_attn/
