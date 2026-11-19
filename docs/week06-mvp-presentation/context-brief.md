# Week 06 MVP presentation: context brief

*Compiled 2026-11-17 from every branch on `origin` plus local `main`. Facts come from the files cited; anything marked **[proposal]** is a draft for the team to decide.*

---

## 0. The two deadlines

| Deadline | What to submit | Key asks |
|---|---|---|
| **18/11, pre-presentation** (`requirements/slides-18-11.md`) | Updated project documentation | 1. **Project Analysis**: problem and requirements, showing CT techniques. 2. **Feature Specification**: list of features with descriptions and expected behaviour. 3. **System Design**: architecture, key components, design decisions. 4. **MVP Feature Selection**: MoSCoW, *which features are in the MVP and which are planned for Week 10, with rationale*. 5. **Testing** (if applicable): plans, cases, results. |
| **21/11, live demo + Q&A, then post-presentation** (`requirements/final-presentation-21-11.md`) | Demo, then updated docs and deliverables | **20 min max** for demo and Q&A. **Live demo comes first**, slides only support it. **Every member** must be able to answer technical questions. Afterwards, submit: changes made from feedback, revised analysis/design/spec, MVP and test updates, and a **short summary of the changes**. |

Graded on: functionality, completeness, quality of the MVP, and **use of computational thinking throughout**.

---

## 1. Project snapshot

- **Title:** Prompt-Guided Navigation in Lecture Videos (CS252, Group 05, 7 members, leader Nguyễn Tấn Minh).
- **Problem:** given a lecture video (or a corpus) and a natural-language prompt, return a ranked list of timestamps for the matching moments.
- **Gap:** YouTube *Ask Gemini* and *Twelve Labs Search* are general-purpose. They miss on-screen text, mix up charts and shapes, and rank look-alikes above the right slide. Ask Gemini also doesn't work on user uploads. LECTURE4ALL is lecture-specific but is only a research demo.
- **Angle:** lecture videos are **piecewise constant**. Index about 50 slide **segments** per hour instead of 3,600 frames, and attach OCR, ASR and figure data to each one.
- **History:** Week 2's topic was a group meeting-place recommender (`docs/week-02/` on `initial-system`). The team switched to lecture navigation in Week 3. Week 5 presented CT and parameter tuning, and Đức Huy revised that deck after instructor feedback (`origin/ndhuy`).

---

## 2. Branch map

| Branch | Owner(s) | Last commit | What's there | Status |
|---|---|---|---|---|
| `origin/initial-system` | Gia Huy (FubuGold, 46 commits), Thiên Ân (Gasmask-Chan), + merges | 2026-11-17 | **The real app.** FastAPI backend, React+Vite+TS frontend, Docker Compose, 6 ADRs, modular 10-stage pipeline, 67 pytest tests, OCR benchmark (merged from `ocr-dev`) | **Demo branch.** Not merged into `main`. |
| `origin/ocr-dev` | Tấn Minh | 2026-11-10 | OCR benchmark (OmniDocBench, 50 pages × variants), Kaggle GPU notebook, `online_ocr.py`, OCR model-selection and tech spec, image-embedding model plan | Merged into `initial-system` |
| `origin/ndhuy` | Đức Huy | 2026-11-12 | H04 slide-pipeline CLI (`src/preprocessing/`), LPM trial, segmenter F1 sweep, data-format spec v0.1 (`queries.json` / ground truth / results format), dataset candidates, **revised W05 deck** (Observe → Pattern → Decision, appendices A–E) | Segmenter logic ported into `initial-system` |
| `origin/tdkhoa` | Đăng Khoa | 2026-11-06 | Alternative "dual-trigger" segmenter (visual pHash diff + ASR pauses), ingestion pipeline scaffold, ASR/OCR engine wrappers | **Not integrated** (the team chose the ndhuy segmenter) |
| `origin/Reasearh_on_ASR` | Trần Thái | 2026-11-16 | Week 4 research: ASR report (faster-whisper large-v3-turbo for EN, PhoWhisper for VI), chart de-rendering report (ChartGemma vs UniChart/DePlot/ChartLlama), `lecture_stt` CLI with benchmark outputs | Research only; `faster-whisper` adopted |
| `origin/main` | Tấn Minh | 2026-11-11 | Docs only: W03 proposal and feature spec, W05 slides | No code |
| local `main` | Tấn Minh | 2026-11-17 | +1 **unpushed** commit "Update W05 presentation resources" | ⚠ see §9 |
| `origin/tandat`, `origin/LyTranThai` | Tấn Đạt, Trần Thái | October | Team-contract edits / "Testing" | Stale |

No member branch for Tấn Đạt holds project code. If anyone will be asked "what did you build?", check that each member has a concrete piece to point to (see §10).

---

## 3. What the MVP actually does today (`initial-system`)

### 3.1 Runnable flow
1. **Upload** a video in the UI → `POST /api/v1/videos/upload` returns `202` with a `job_id`. Nginx accepts up to 1 GB (fixed 17/11).
2. The frontend **polls** `GET /jobs/{id}` every 2 s. Job stages: `segmenting 20% → transcribing 40% → ocr 60% → figure_detection 80% → indexing 95% → completed`.
3. **Search** box → `POST /api/v1/search` (`max_results=5`, `min_confidence=0.40`, VLM verify on by default) → ranked hits with timestamp, confidence, reason, modalities, slide snippet, speech snippet and thumbnail.
4. **Click a hit** → the player seeks to the timestamp. Video streams with HTTP Range (`206`).
5. Also present: video list/delete, corpus CRUD, metadata extract/export/import (`metadata.json`), centralized logging and request-monitoring middleware.

### 3.2 ⚠ Real models are OFF by default
Every stage is a **mock** unless its env flag is set. `docker-compose.yml` sets **none** of them:

| Flag | Real stage when `=1` | Mock behaviour when unset |
|---|---|---|
| `USE_REAL_SEGMENTER` | PySceneDetect ContentDetector, t=8, 2 fps, min 2 s, keyframe + dHash64 | 5 fixed 180 s "CNN architectures" slides with placeholder images |
| `USE_REAL_ASR` | faster-whisper (`ASR_MODEL`, default `small`; int8 on CPU, fp16 on CUDA; `ASR_LANGUAGE=en`) | Canned transcript |
| `USE_REAL_OCR` | PP-StructureV3 (PP-OCRv6_small det/rec + PP-FormulaNet_plus-S) **and** the PP-StructureV3 figure detector | Canned OCR text and figures |
| `USE_REAL_EMBEDDER` | sentence-transformers `all-MiniLM-L6-v2` (384-d) | **Random vector seeded by character sum**, so dense search is meaningless |
| `USE_REAL_VERIFIER` | Gemini Flash if `GEMINI_API_KEY` is set, else perceptual word-overlap fallback | Always "verified", conf 0.92, canned VGG/ResNet/AlexNet reasons |

Paddle, scenedetect and faster-whisper are **commented out** in `backend/requirements.txt`, so the Docker image can't run the real stages even with the flags set. On 17/11 the frontend dev noted they were "still getting mock respond from backend" (`ai-usage/Thien-An/week-06.md`).

**Before 21/11:** build and rehearse a "real" config (flags + deps), pre-ingest 2–3 demo videos (real ingestion is slow on CPU), and plan the demo prompts around what actually works.

### 3.3 Online search, as implemented
- **Intent parser** (rules): sets figure type from keywords (graph/chart → chart, diagram, table, formula, code, image), picks up quoted text, colours and a crude temporal cue. `topic` is the raw prompt. **`on_screen_text` and `temporal` are parsed but never used.**
- **Lexical:** BM25Plus over `ocr_text + asr_transcript` per segment (whitespace tokens, no punctuation stripping).
- **Dense:** FAISS `IndexFlatIP` on L2-normalized 384-d vectors of the same combined text.
- **Fusion** (`ReciprocalRankFusionRanker`, though it is **not RRF**): `score = BM25 + 2.0 × max(0, cosine)`, × **1.20** if the slide has the requested figure type. Confidence = `clamp(score / max_score, 0.40, 0.99)`.
- **Verify:** final conf = mean(candidate conf, verifier conf).
- **Scope:** the UI searches **one video at a time** (selected or first ready). The backend supports `target.type="corpus"`.

### 3.4 Offline ingestion, as implemented
Segmenter and ASR run concurrently (`asyncio.gather`). Then OCR and figure detection run over each keyframe, sequentially. Words are assigned to a segment by start time. If a segment has no text, it gets a synthetic `"Slide i: <figure types>"` so its embedding isn't empty. Everything goes to SQLite (WAL) plus per-video FAISS/BM25 files under `backend/indices/{video_id}/`.

---

## 4. Computational thinking evidence (for "Project Analysis")

| Pillar | Evidence you can show | Source |
|---|---|---|
| **Decomposition** | 4 views: search strategy, **video categories**, **prompt categories** (speech / visual / on-screen text / compound / temporal / missing), project phases. Structural split into subgroups. System split into **10 pluggable modules** (5 offline, 5 online). | proposal §4.1; W05 slides; v1 ADR |
| ↳ data-driven | One cutting rule on 22 videos gives **1 to 590 cuts per 10 min** depending on video type, so each type is its own sub-problem | ndhuy deck "Why split by video type?", Appendix D |
| **Pattern recognition** | Slides are piecewise constant. Speech is about the slide on screen. Prompts share a small schema. Slides repeat (VGG graph ×3). **Cost ladder** of sources (captions ≈0 s → ASR ~2 min/h on RTX 3060 → OCR 5–15 min/h → VLM per query). Text types (paragraph / formula / table) need different readers. | proposal §4.2; W05 deck |
| **Abstraction** | Video → ordered `Segment{start,end,keyframe,ocr,figures,asr_words,embeddings}`. Prompt → `QuerySchema{topic,on_screen_text,figure_type,visual_attrs,temporal}`. Answer → `(video,timestamp,reason,confidence)`. Pydantic contracts with invariants: bbox in [0,1], seconds, ‖v‖=1. ABCs + env-flag DI. | proposal §4.3; `adr/pipeline-model-io-specification.md`; `backend/app/schemas/pipeline.py` |
| **Algorithm design** | Offline 6 steps and online 6 steps (parse → filter → score → rank/group → verify → answer). Implemented: concurrent ingest, hybrid BM25 + dense, figure-type boost, threshold. Planned: cheapest-source-first early exit at confidence ≥ τ. | proposal §4.4; orchestrator |
| **Parameter tuning (inductive)** | **(1) OCR input resolution:** 5 resolutions × 49 slides. Accuracy is flat (text F1 ≈ 95–97 % text-only, ≈ 81 % on formula slides), time drops from 20.5 s/slide (original) to ≈ 5.5 s (≤ 720p), so use **720p**. **(2) Segment threshold t:** F1 is 0.28 at t=2 (LPM's suggestion), **0.91 at t=8**, 0.43 at t=27. Same t=8 gives 688 segments on The Cherno vs 3 on Corey Schafer, so the best t depends on video type. | W05 slides; `src/ocr/benchmark/results/report.md`; `docs/h04/segmenter-f1.txt` |
| **Design decisions as CT** | Tech stack ADR (decompose criteria → filter → choose React + FastAPI). OCR: general reader ≈ 6× faster on text slides, but **0 %** on formulas, so route by type. ASR weighted scoring (acc 0.45 / speed 0.40 / mem 0.15) picks faster-whisper. Chart model weighted leaderboard picks ChartGemma. | `adr/tech-stack.md`; ndhuy deck; `Reasearh_on_ASR/docs/Week04/*` |

---

## 5. Feature specification (existing doc + implementation status)

Base: `docs/features-specification.md` (identical on `main` and `initial-system`). Status checked against code:

| # | Feature | Status in code |
|---|---|---|
| 1.1 | Single video upload | ✅ real |
| 1.1 | Batch / folder ingestion | ⚠ corpus API exists; no folder upload in UI |
| 1.1 | Basic vs deep preprocessing | ⚠ `mode` passes through but doesn't change behaviour |
| 1.2 | NL prompt; speech / on-screen text / visual queries | ✅ lexical + dense over OCR+ASR text (needs real flags) |
| 1.2 | Compound queries | ⚠ only by fusing scores on the same segment |
| 1.2 | Temporal queries ("second time…") | ❌ parsed, unused |
| 1.2 | Missing / out-of-corpus → "not found" | ❌ effectively never triggers (top hit is always 0.99, clamp floor = threshold) |
| 1.3 | Ranked timestamps + reason + confidence | ✅ (reason text is generic or mock) |
| 1.3 | Jump to timestamp, streaming player | ✅ |
| 2.1 | Frame sampling, slide segmentation, keyframe + hash | ✅ real (PySceneDetect t=8, 2 fps, dHash64) |
| 2.2 | ASR with word timestamps, per-segment alignment | ✅ real (faster-whisper) |
| 2.3 | OCR incl. formulas → LaTeX | ✅ real (PP-StructureV3); ⚠ **720p downscale not applied** |
| 2.3 | Figure detection: type + bbox | ✅ layout boxes; ❌ colours, chart de-rendering |
| 2.4 | `ocr_vec`, `asr_vec`, `keyframe_vec`, `figure_vecs` | ⚠ one combined text vector only; no image embeddings |
| 2.4 | Dual index (lexical + vector) | ✅ BM25Plus + FAISS |
| 3.2 | Hard-constraint filtering | ❌ (only a soft ×1.2 boost) |
| 3.4 | Near-duplicate grouping via keyframe hash | ❌ hash stored, unused |
| 3.5 | VLM verification | ⚠ Gemini path exists; default is mock |
| 4 | Benchmark Hit@1/5, MRR, not-found rate, latency; baselines | ❌ format spec written (`ndhuy: docs/data-format-spec.md`), but **no `queries.json`, no retrieval eval** |

---

## 6. MoSCoW draft **[proposal]**, grounded in what's done

**Must (in MVP, demo on 21/11)**
- Upload a lecture video, see job progress, get indexed with real segmentation, ASR and OCR.
- Prompt search on one video with hybrid BM25 + semantic ranking, returning a ranked list of timestamps with snippets and confidence.
- Click a hit to seek the player (byte-range streaming) and see the keyframe thumbnail.
- *Rationale:* this is the smallest end-to-end loop that proves the core claim (finding slide text and speech that general tools miss). Every piece already exists in code.

**Should (Week 10)**
- Corpus-wide search from the UI, and folder upload.
- Use the parsed `on_screen_text` as a hard filter/boost (this is the Gemini "fail 1" case).
- Calibrated "not found" (absolute rather than relative confidence).
- Deduplicate repeated slides by `keyframe_hash`; temporal "N-th occurrence".
- Apply the tuned 720p OCR downscale; per-video-type segment threshold.
- **Retrieval benchmark** (`queries.json`, ~150–200 queries, Hit@1/5, MRR) vs Twelve Labs and the OCR-keyword baseline.
- Real VLM verification (Gemini Flash) on the top-k.

**Could**
- Cost-ladder early exit (captions, chapters, slide PDF first).
- Image embeddings for figures (`src/image-embedding/model-selection-plan.md`: WeMM / Qwen3-VL-Embedding).
- Chart de-rendering (ChartGemma).
- Animation and screencast segmentation (tdkhoa's dual-trigger, ASR-sentence cuts).
- LLM intent parser. (Slide-deck / image-set input dropped per instructor feedback: timestamps only make sense for videos.)

**Won't (this term)**
- Vietnamese (PhoWhisper researched, deferred).
- Live/streaming ASR, model fine-tuning, user accounts/auth, multi-user deployment.

---

## 7. System design material (ready to reuse)

- **Topology:** browser → Nginx (frontend container, `:3000`, proxies `/api`) → FastAPI `:8000` → SQLite (WAL) + FAISS + BM25 + local files (uploads, keyframes, indices) on host volumes. `docs/high-level-architecture.md` has Mermaid diagrams (topology, upload sequence, offline flow, online flow, ER).
- **Layering:** routers → services → pipeline orchestrator → stage ABCs → implementations (real or mock via env).
- **ADRs on `initial-system`:** `api-design`, `backend-architecture`, `database-and-storage`, `pipeline-model-io-specification`, `tech-stack`, `v1-pipeline-implementation-and-model-selection`.
- **Key design decisions to defend:**
  - Segment, not frame, as the unit.
  - Heavy work offline, read-only online search (< 500 ms target).
  - Pluggable stages so subgroups work in parallel.
  - Mocks for offline CI.
  - Shared embedder for query and index.
  - Synthetic text for empty slides.
  - SQLite + FAISS for zero external services.
- **Doc vs code mismatches to fix before submitting:**
  - The architecture doc says **EasyOCR**, **Whisper**, **1 fps**, Video.js player. Code uses PP-StructureV3, faster-whisper, 2 fps, and custom `<video>` controls (Video.js is in `package.json` but not used in the components).
  - The v1 ADR says **BM25Okapi** (k1=1.5, b=0.75) and `ch_PP-OCRv4`. Code uses **BM25Plus** (library defaults) and `PP-OCRv6_small`.
  - The ADR says ASR default `small.en`. Code default is `small`.
  - The ranker is called "Reciprocal Rank Fusion" but is a weighted score sum.
  - Modality labels are misleading: lexical hits are tagged `OCR` and dense hits `VISUAL`, but both search combined OCR+ASR text.

---

## 8. Testing material

| What | Result | Where |
|---|---|---|
| Backend pytest suite: **67 tests**, unit / integration / e2e (pytest markers). Unit: segmenter, ASR, OCR, embedder, verifier, ranker boost, schemas, orchestrator, logging. Integration: all routers. E2E: full mock pipeline. | Runs on mocks; **I did not run it**. Note pytest is not in the Docker image (`Thien-An/week-06.md`). | `backend/tests/`, `pytest.ini` |
| OCR benchmark: 50 OmniDocBench slide pages × clean / video-480 / 5 resolutions, CPU | PP-OCRv6 BoW F1 76.7, formula 0 %, 2.7 s/img. PP-StructureV3 F1 85.4, formula sim 63.4, 10.7 s/img. ≤ 720p gives the same accuracy and 2–3× faster. | `src/ocr/benchmark/results/report.md` |
| Segmenter vs LPM manual boundaries (±3 s), 5 videos, 3.6 h | Every frame: P 0.89 / R 0.93 / **F1 0.91**. 2 fps: F1 0.80, rising to 0.89 once the 2 s minimum is applied correctly (fix is in `initial-system`). | `ndhuy: docs/h04/segmenter-f1.txt`, deck App. D |
| End-to-end H04 CLI run (9-min bio lecture, RTX 3060) | 12 slides, 1,648 words, 75 OCR lines, 43 s total | `ndhuy: docs/h04/run-log-bio2.txt` |
| ASR CLI experiments | Mode/setting sweeps (greedy, no-VAD, high-accuracy, 30-min synthetic) | `Reasearh_on_ASR: lecture_stt/output/` |
| **Retrieval accuracy (Hit@k / MRR)** | **Not measured yet.** This is the biggest gap a TA can poke at. Even 10–20 hand-labelled queries on the demo videos would give you a results table. | data-format spec defines the format |

---

## 9. Risks and housekeeping (do before the demo)

1. **Mocks by default.** See §3.2. A demo on default Docker returns canned VGG/ResNet results whatever you upload.
2. **Thumbnails 404 from the backend.** Search builds `/media/keyframes/{video}/{segment_uuid}.jpg`, but the segmenter saves `seg_001.jpg`. The frontend retries with the index-based name as a workaround. The proper fix is backend-side (`orchestrator.py` hit construction vs `segmenter.py` filenames).
3. **Confidence is relative.** The top hit is always 0.99, so "not found" never fires. Avoid out-of-scope prompts in the demo, or fix this first.
4. **Real ingestion is slow on CPU.** OCR runs at ~8–20 s per keyframe (PP-StructureV3); 50 slides ≈ 10+ min. Pre-ingest the demo videos, and maybe show one short upload live.
5. **`initial-system` is not merged into `main`.** Decide which branch you'll present and submit, and tag it.
6. **Local `main` has an unpushed commit (07c6ef8)** that, besides re-compressing W05 images, adds **839 files** under `src/ocr/benchmark/` including `__pycache__/`, `data/` and per-image `preds/`. You probably don't want to push that as is.
7. `docs/week06-mvp-presentation/` (requirements + this brief) is untracked on `main`.

---

## 10. Who did what (so everyone can answer Q&A)

| Member | Concrete artifacts in the repo |
|---|---|
| **Nguyễn Tấn Minh** (leader) | OCR planning, runner and benchmarks, Kaggle notebook, resolution fine-tune experiment, `online_ocr.py`, OCR and image-embedding model-selection plans, W03 proposal, feature spec, W05 slides (`ocr-dev`, `main`) |
| **Trần Gia Huy** (system design) | Backend scaffold, routers, schemas, SQLite/FAISS/BM25, Docker, ADRs (api, backend, DB, pipeline I/O, v1 pipeline), orchestrator, metadata services, integration of OCR/ASR/segmenter, logging/monitoring, test tiers (`initial-system`) |
| **Bùi Đỗ Thiên Ân** (algorithm/logic) | React+TS frontend: input layout, chat/search stream, video preview, collapsible panel, byte-range streaming hookup, upload/search wiring, confidence sync, seek fixes, thumbnail fallback, nginx 1 GB (`initial-system`) |
| **Nguyễn Đức Huy** (front-end role) | LPM trial, segmenter threshold sweep (t=8, F1 0.91), H04 slide pipeline CLI + validator, data-format spec, dataset candidates, revised W05 deck (`ndhuy`). His segmenter is the one used in the app. |
| **Trần Đăng Khoa** (backend) | Alternative dual-trigger segmenter, ingestion pipeline scaffold, engine wrappers (`tdkhoa`, not integrated). Assigned dataset/query collection. |
| **Lý Trần Thái** | ASR research report, chart de-rendering report, `lecture_stt` CLI + benchmarks (`Reasearh_on_ASR`). Assigned ASR/graph understanding. |
| **Ngô Tấn Đạt** (security & data) | No code branch found. Assigned dataset/query collection and ASR/graph per the W05 structural-decomposition slide. |

Note that Thiên Ân and Đức Huy's actual work is the reverse of their contract roles (frontend vs algorithm). Say so if asked, or update the team contract.

---

## 11. Likely TA questions → where the answer is

- *"Why segments, not frames?"* → piecewise-constant pattern; ~50 vs 3,600 units per hour (proposal §4.2).
- *"How did you pick threshold 8 / 720p?"* → measured sweeps (§4 parameter tuning), not defaults.
- *"Why BM25 **and** dense?"* → exact on-screen strings and identifiers vs paraphrased concepts (architecture §5.3).
- *"How is the confidence computed? When do you say not found?"* → §3.3. Be honest, or fix it first.
- *"How do you handle compound / temporal / visual-only prompts?"* → compound by score fusion on the same segment; temporal and image embeddings are Should/Could (§6).
- *"How do you know it's better than Twelve Labs / Gemini?"* → failure cases (proposal §2) plus whatever retrieval eval you add (§8 gap).
- *"What happens with animation or screencast videos?"* → measured failure (688 vs 3 segments) → per-type rule / ASR-sentence cuts (tdkhoa's dual trigger).
- *"Where is CT in the code?"* → ABC interfaces (abstraction), 10 modules (decomposition), concurrent ingest and fusion (algorithm), tuned parameters (pattern/induction).

---

## 12. Source index

- Requirements: `docs/week06-mvp-presentation/requirements/{slides-18-11,final-presentation-21-11}.md`
- Proposal / spec: `docs/week03-topic-propose/{current-project-proposal,features-specification}.md`
- W05 deck: `docs/week05-presentation/slides.tex` (main). Revised deck: `origin/ndhuy:docs/week05-presentation-ndhuy/`
- Architecture / ADRs / API: `origin/initial-system:{docs/high-level-architecture.md, docs/api-documentation.md, docs/pipeline-models-and-hyperparameters.md, docs/pipeline-integration-guide.md, adr/*.md}`
- Core code: `origin/initial-system:backend/app/pipeline/{orchestrator.py, ingestion/*, retrieval/*}`, `backend/app/core/search_index.py`, `frontend/src/{App.tsx, services/api.ts, components/*}`
- Results: `src/ocr/benchmark/results/report.md`; `origin/ndhuy:docs/h04/*`
- AI logs: `origin/initial-system:ai-usage/{Gia-Huy,Thien-An}/*`, `ai-usage/week-0{4,5}-ocr-branch.md`
