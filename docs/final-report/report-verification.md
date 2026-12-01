# Report verification (sections 2, 3, 6 and appendices)

Checked against the code on `main` (2026-12-01). ✅ = matches the code, ⚠️ = partly wrong or overstated, ❌ = wrong, ❓ = cannot be checked from the repo.

## Section 2: Pattern Recognition (is each pattern really used?)

| Pattern | Used? | Notes |
|---|---|---|
| P1 Piecewise-constant slides | ✅ used | Segments, not frames, are the unit. ⚠️ "~30–60 states per hour" contradicts our own Table 2: 6–25 cuts / 10 min = **36–150 per hour**. So "60–100× fewer than 1 fps" should be **~24–100×**. |
| P2 Speech explains the slide on screen | ✅ used | Words are assigned to the segment whose span contains the word's start (`segment_words`); OCR, figures and the image vector are all stored per segment. |
| P3 Filler words in prompts | ✅ used | `text_tokenizer.py` drops stopwords and search-filler words for both the BM25 index and the query. `DefaultIntentParser` extracts figure type, quoted text and first/second half. ⚠️ The dense (SigLIP 2) query embeds the topic *with* filler words; only the temporal phrase is removed. |
| P4 Wait once, search fast | ✅ used | ⚠️ "keep online search strictly read-only / all heavy ML offline" is overstated: every query runs a SigLIP 2 text forward pass, and optionally a Gemini call. |
| P5/P6 Three kinds of slide text, route by type | ✅ mostly used | PP-StructureV3 with `PP-OCRv6_small_det/rec` + `PP-FormulaNet_plus-S` is real. ⚠️ Tables: our code stores table regions only as figure boxes (`table_data=None`); table structure/cell recognition is not used. ⚠️ Figure 2 calls FormulaNet-**S** the "heavy model"; caption says "matching Presentation Slide 14". |
| Modality cost ladder | ❌ not used | No captions/metadata are ever ingested, and no early-exit ladder exists. The timings (ASR ~2 min/h, OCR 5–15 min/h) come from the proposal, not from this pipeline. Suggest dropping it or marking it as future work. |

## Section 2: Abstraction

- ✅ Model names in Table 3 exist (`SegmentRecord`, `OCRResultRecord`, `FigureRecord`, `TimedWordRecord`, `QuerySchema`, `SearchHit`).
- ⚠️ "User prompt: typos left out": typos are not handled anywhere. They are not left out on purpose.
- ❌ "depends strictly on **ten** ABCs": the list has 9 base classes. M7/M8 are concrete classes (`LexicalSearchEngine`, `DenseVectorSearchEngine`), and the orchestrator is typed against them, not against an ABC.
- ✅ The `USE_REAL_*` flags are correct. Worth adding: `USE_CHART_PROCESSOR`, and the fact that every flag defaults to **mock (0)** in `docker-compose.yml` and `.env.example`.
- ⚠️ Pydantic: bbox range and order ✅, `end ≥ start ≥ 0` ✅. Embedding **length == dimension** is checked, but **L2 normalisation is not** validated by the schema.

## Section 3: Iterative CT and trade-offs

### Iteration 1 (segmenter, OCR resolution)
- ❌ `min_scene_len = 2.0 s`: the app uses **5.0 s** (`PySceneDetectVisualSegmenter.process(min_duration=5.0)`, and the orchestrator doesn't override it).
- ⚠️ F1 = 0.91 at t = 8 was measured **analysing every frame**. At the 2 fps the app uses, F1 was 0.80, then **0.89** after the 2 s minimum fix (`week06-mvp-presentation/context-brief.md`). (I used the 0.89 wording in the new Section 5.)
- ⚠️ "on camera+screencast videos, t=8 produced 688 vs 3 cuts": it is 688 on a screencast+camera video (The Cherno) vs **3 on an editor-only** video (Corey Schafer).
- ❓ Dual-trigger "rejected because lecturers pause mid-slide": not in this repo. The week-06 brief lists it as a *future* option for animation/screencast videos, not as rejected.
- ✅ Resolution numbers match `src/ocr/benchmark/results/report.md`. ⚠️ The text implies 720p was adopted, but **no downscale is applied** in `ocr.py` (Section 6 admits this).

### Iteration 2 (OCR routing, ASR choice)
- ✅ All OCR benchmark numbers match `report.md`.
- ⚠️ "`OCR_FORMULA_MODEL=L` configurable": any suffix works (S/M/L). The benchmark compared **M**.
- ⚠️ "eliminated 50% redundant compute": the shared PP-StructureV3 cache (M3 + M4 share one pass) is real, but the 50% was never measured.
- ✅ dHash reuse at ≤ 4 bits, faster-whisper `small` (float16 CUDA / int8 CPU), `beam_size=1` and VAD on are all correct. ✅ The 0.45/0.40/0.15 ASR score is in the week-06 brief (from the ASR research branch).
- ❓ "removed unused package in cleanup commit `L2`": `L2` looks like an audit item ID, not a commit. Rephrase or drop it.

### Iteration 3 (embeddings, out-of-domain, visual dilution)
- ✅ 3a: MiniLM 384-d → SigLIP 2 768-d (ADR).
- ✅ 3b: 64-token limit, 40-word windows with 10 overlap, 0.6/0.4 OCR/ASR, 50/50 image/text fusion. ❓ "453 tokens" is not recorded in the repo.
- ✅ 3c: the old relative confidence and the four fixes (tokenizer; gate 0.5 / 2 / 0.60; 0.30 floor and `conf_scale`; zero-overlap rejection) match the code. ⚠️ "structured YES/NO parsing in FastVLMVerifier" was true at commit `ea45bc3`. It is now a JSON schema (`_GeminiBatchVerdict`) behind a 4-model Gemini ladder.
- ❓ / ❌ 3d: the source `temp/qa-accuracy-report.md` is git-ignored and **not on disk**, so none of it can be checked. The numbers are also **inconsistent with the code**. With S(slide 13) = 2.96 and max S = 15.70, the ranker gives c = 2.96 / 15.70 ≈ **0.19 < 0.40**, so slide 13 is dropped before verification and cannot appear as "#3 at 71.51%". Either the audit ran an older ranker or the numbers are off. A cosine of 0.88 between a text query and a fused SigLIP 2 vector is also unusually high; recheck it. The same numbers appear in Section 5 (Table 6 and the error analysis) and Appendix C (F-06).

### Iteration 4 (concurrency, progressive indexing, effort, charts)
- ⚠️ "wrapped all CPU-heavy stages in `asyncio.to_thread`": ingestion now runs on its **own thread pool** (`_ingestion_executor`), and jobs are **queued, 1 at a time by default** (`INGESTION_MAX_CONCURRENT_JOBS=1`). Search uses `asyncio.to_thread`. The queue is worth mentioning.
- ⚠️ The five stage names are correct, but they are **not sequential**: ASR runs from the start, in parallel with segmenting, visual indexing and OCR. The arrow chain is misleading.
- ✅ SSE endpoint, `partial_segment_ids`, effort levels 25/50/75/100 % with `ASR_SHARE=0.4`.
- ✅ chart_processor: YOLOv8n DocLayNet, extractors `qwen2-vl`/`smol-vlm`/`deplot`, IoU ≥ 0.5, no canned output. Note: the default extractor is `none` (detection only).
- ✅ Trade-off table: +710 MB matches the ADR (~800 MB vs ~90 MB).

## Section 6: verification and what to keep

**6.1 Safeguards:** mostly ✅. Extension whitelist, 1 GB cap in Nginx and FastAPI, path confinement (`paths.py`), 416 on bad ranges, `completed_with_errors`, `IngestionCancelled`, CORS, `.env` secrets, `_GeminiBatchVerdict`, 20 s / 45 s limits. ❌ "`/metadata/import` and `/metadata/export` are disabled unless `ENABLE_ADMIN_ENDPOINTS=1`": **only import** is gated, and the paths are `/videos/{id}/metadata/import|export`.

**6.2 Limitations:** all five ✅ true in the code: unnormalised `BM25 + 2·cos`, the 0.60 cosine needs recalibration (the code comment says so), the figure type is only a soft boost, `keyframe_hash` is used only for OCR reuse, no 720p downscale, the eval harness exists (`backend/scripts/eval_search.py`) but has no benchmark results, a fixed t = 8, and a demo-only login.

**6.3 Roadmap:** nothing in it is implemented. That is fine for a roadmap, but the specific commitments are not backed by anything: `w_dense = 0.75`, 200 queries over three domains, and the "v1.1/v1.5/v2.0" labels.

**Recommendation:**
- **Keep 6.2** (honest, all true, and the most useful part). **Merge 6.3 into it** as one table, *Limitation → Planned fix*, and drop the version labels.
- **Cut 6.1 to 2–3 sentences** pointing to Appendix C. Its threat matrix already covers upload DoS, path traversal, secret leakage and prompt injection. Fix the admin-endpoint claim.

## Appendices
- **A:** ✅ The ER schema matches `db_models.py`, and the routes match the routers. Fixed: the metadata endpoint path and method (`GET/POST /videos/{id}/metadata/export|import`, only import gated).
- **B:** ✅ OCR table matches `report.md`. Fixed: the test suite is now **286 passed** (51 files: 27 unit, 23 integration, 1 e2e; I ran it on 2026-12-01) instead of "238 passed, 10 skipped / 41 files". chart_processor has 11 test files, not 10. `tsc --noEmit` passes.
- **C:** ✅ F-04 (`av<18`), F-05 (cu12 wheels + `LD_LIBRARY_PATH`), F-08, F-09 (`save-update, merge`) and F-10 checked in the code/requirements. Left unchanged. F-06 has the same unverifiable LIN101 numbers as above.

## Other things noticed
- `main.tex` references cite `temp/qa-accuracy-report.md`, which is not in the repo.
- The executive summary repeats "~30–60 states per hour" and F1 = 0.91. I only updated its test count.
