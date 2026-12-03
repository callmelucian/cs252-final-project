# Chart & Graph Processor Development Report: Choices, Constraints, Empirical Benchmarks & Architectural Pivots

> **Course:** CS252 – Computational Thinking (AY 2026–2027)  
> **Project:** Prompt-Guided Navigation in Lecture Videos (Group 05)  
> **Branch:** `Chart/Graph-Processor` (converging toward `main`)  
> **Scope:** End-to-end engineering trace of the Chart/Graph extraction subsystem across all project phases (`Week 04` Survey → `chart_processor` v1 → CPU-Only Video Scanning → Native OCR Extraction → End-to-End 8-Video Validation).  
> **Companion Specifications & Logs:**
> - [`docs/chart_handover.md`](./chart_handover.md) — Current v2 CPU Handover (CT Pillars, CLI & `main` Convergence)
> - [`docs/asr_development_report.md`](./asr_development_report.md) — Sister subsystem methodology and empirical report
> - [`chart_processor/README.md`](../chart_processor/README.md) — v1 Package Overview *(see `docs/chart_handover.md` for v2 CPU CLI & `42/42` test baseline)*
> - [`chart_processor/config/default.yaml`](../chart_processor/config/default.yaml) — Current Production Pipeline Configuration
> - [`helper/video_chart_scanner.py`](../helper/video_chart_scanner.py) — Video Scanning, Segment Merging & Debug Telemetry Harness
> - [`chart_processor/src/chart_processor/pipeline.py`](../chart_processor/src/chart_processor/pipeline.py) — Unified Image & Video Processing Orchestrator

---

## Executive Summary: Five-Phase Decision Progression

Across five iterative engineering phases, the Chart/Graph subsystem evolved from a GPU-heavy multimodal literature proposal (`ChartGemma 3B`, `0` local runs) into a **CPU-first, decoupled two-stage video scanner and native OCR/geometry extractor** running at **`5.73–8.59 FPS` end-to-end on real educational lectures** and **`96.69%` true-negative accuracy** (`3.31%` false-positive rate) on non-chart/adversarial video streams — without touching GPU VLMs during frame scanning.

| Phase | Hardware Target & Constraint | Models / Strategies Tested | Concluded Choice | Key Quantitative Evidence |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 1: Week 04 Survey** | Assumed `12 GB` GPU (`RTX 3060` / T4 / P100); `0` local runs | `ChartGemma (3B)`, `UniChart (140M)`, `DePlot (282M)`, `ChartLlama (7B/13B)` | **ChartGemma (`3B`)** *(theoretical)*; **UniChart (`140M`)** edge backup | Weighted literature scores (`1–10`): ChartGemma **`7.90`** vs. UniChart **`7.65`**, DePlot **`6.85`**, ChartLlama **`6.25`** |
| **Phase 2: `chart_processor` v1** | Target laptop had **RTX 2050 `4 GB` VRAM** (`2,867 MB` 70% cap); slide fixtures | Decoupled 4-module pipeline; `Qwen2-VL-2B` NF4 / `SmolVLM-500M` / `DePlot` + `YOLOv8n-DocLayNet` | **Single-pass `YOLOv8n-DocLayNet` + Early Exit + 2-Tier Resize (`640px` / `589,824 px`) + 4-bit VLM** | `4/4` `Test_Sample` slide pass (`92%` bar chart HUD conf, `0` FPs on 2 text slides); **`32/32` tests** passing |
| **Phase 3A–3D: CPU Pivot & Detector Evolution** | **`i5-13420H` CPU-only** (`CUDA: False`); strict **`>= 5 FPS`** real-time scan budget | COCO+Heuristic vs. DocLayNet vs. `PP-DocLayoutV3` vs. **`TwoStageChartDetector` (`DocLayNet` + zero-shot `TinyCLIP-40M` + Scene Gate)** vs. Fine-Tuned `tinyclip_chart_head.pt` | **Scene-Gated `TwoStageChartDetector` (Pure Zero-Shot `TinyCLIP` + `v3` Prompts)** | COCO FP **`60.77%`** (`570/938`) → DocLayNet **`5.26%`** → Two-Stage **`0.13%`** (`1/741` @ `10.02 FPS`); `PP-DocLayoutV3` ~`1.25 FPS` cancelled; LOVO head collapsed to **`33.0%–55.2%`** recall & **`26.5%`** OOD slide |
| **Phase 4A–4B: CPU Extractor & Verifier Selection** | Extract structured JSON once per merged segment under CPU ceiling (`< 5s/seg`) | `google/deplot`, `SmolVLM-256M`, `SigLIP-2 Base`, `winocr`, `OnnxTR`, **`RapidOCR (PP-OCRv4)` + OpenCV + shared `TinyCLIP`** | **`native-ocr` (`RapidOCR` + OpenCV + shared `TinyCLIP`)**; **`SigLIP-2` disabled by default (`verify_segments: false`)** | DePlot hung **`>180s`**; SmolVLM took **`26.91s/fr`** & hallucinated; RapidOCR took **`1,358.1 ms`** (`13.7` tokens incl. math & rot-Y) vs. `winocr` `17.3 ms` (`6.9` tok) |
| **Phase 5A–5B: End-to-End 8-Video Validation** | Full CPU video streams across **`160.42 min`** (`8` distinct YouTube lectures & stress clips) | End-to-end `FFmpeg` `2.0s` + Scene Gate + `TwoStageChartDetector` + `NativeOCRExtractor` (`--debug`) | **Production CPU Stack Concluded (`42/42` unit tests)** | **`5.73–8.59 FPS`** on `4/5` full lectures (`106` segments extracted across `154.26 min`); **`96.69%`** TN accuracy (`5.31 FPS`) on `3` short non-chart videos + caught all `3` real embedded charts in `Python in 100s` |

---

## Phase 1: Literature Survey & Ideal-Hardware Selection (Week 04)

### 1.1 Choices Considered & Evaluation Criteria

During Week 04 (archived on `Reasearh_on_ASR:docs/Week04/chart_graph_processing_report.md`), the team surveyed four dedicated chart-understanding architectures prior to writing local extraction code:

1. **`ChartGemma (3B)`** (`google/chartgemma`): Built on the `PaliGemma` (`SigLIP` + `Gemma-2B`) vision-language backbone, trained directly on chart reasoning, table derendering, and summarization tasks.
2. **`UniChart (140M)`** (`vis-nlp/UniChart`): Lightweight `Donut`/`BART`-style encoder-decoder trained specifically on chart-to-table and chart-QA pretraining tasks.
3. **`DePlot (282M)`** (`google/deplot`): Google's `Pix2Struct`-based modality translator that linearizes plot pixels into structured Markdown/pipe-delimited tables.
4. **`ChartLlama (7B/13B)`**: High-capacity `LLaVA`/`LLaMA-2` instruction-tuned chart generalist requiring data-center or `>= 16–24 GB` VRAM when unquantized.

Because **`0` local benchmarks** had been executed yet, candidates were scored on a normalized `1–10` rubric across five public benchmarks (**`ChartQA` ~35k**, **`Omni-Chart-600K` ~600k**, **`PlotQA` 28.9M**, **`ExcelChart400K` 400k**, and **`Chart-to-Text` >44k**) assuming a **`12 GB` consumer GPU** (`RTX 3060` / T4 / P100):

$$\text{Category Score} = 0.50 \cdot \text{Accuracy} + 0.35 \cdot \text{Speed} + 0.15 \cdot \text{Memory}$$

$$\text{Final Weighted Score} = 0.30 \cdot \text{Bar} + 0.40 \cdot \text{Line} + 0.30 \cdot \text{Sparse}$$

### 1.2 Empirical Survey Scorecard & Initial Recommendation

| Rank | Candidate Model | Backbone / Size | Bar Score | Line Score | Sparse Score | Speed Score | Accuracy (Weighted Avg) | Final Weighted Score | Week 04 Status |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **1** | **`ChartGemma`** | `PaliGemma` (`3B`) | `8.00` (`Acc 9.0`) | `7.75` (`Acc 8.5`) | `8.00` (`Acc 9.0`) | `7.00` | `8.80` | **`7.90`** | Primary Recommendation |
| **2** | **`UniChart`** | `Donut/BART` (`140M`) | `8.50` (`Acc 7.0`) | `7.50` (`Acc 5.0`) | `7.00` (`Acc 4.0`) | `10.00` | `5.30` | **`7.65`** | Edge / Light Backup |
| **3** | **`DePlot`** | `Pix2Struct` (`282M`) | `7.00` (`Acc 8.0`) | `7.00` (`Acc 8.0`) | `6.50` (`Acc 7.0`) | `6.00` | `7.70` | **`6.85`** | Table-Extraction Specialist |
| **4** | **`ChartLlama`** | `LLaVA` (`7B/13B`) | `6.35` (`Acc 9.0`) | `6.10` (`Acc 8.5`) | `6.35` (`Acc 9.0`) | `4.00` | `8.80` | **`6.25`** | Disqualified (Memory/Speed) |

![Phase 1 Week 04 Candidate Chart Model Survey](./assets/chart_phase1_survey_bars.png)

### 1.3 Why Phase 1 Assumptions Failed in Practice

Although `ChartGemma (3B)` won the theoretical Week 04 scorecard (`7.90/10`), it rested on two unverified premises:
1. **Unverified `12 GB` GPU headroom:** When inspected on the target engineering laptop, the discrete GPU was a **4 GB NVIDIA RTX 2050** already sharing ~`0.6–0.9 GB` with Windows Desktop Window Manager (`DWM`). A `3B`-parameter `PaliGemma` checkpoint (`~6.0 GB` in FP16, `> 2.5–3.2 GB` plus KV-cache even quantized) left near-zero headroom alongside ASR (`Whisper`) and frame decoders.
2. **Chart-crop vs. full-slide mismatch:** Academic chart benchmarks (`ChartQA`, `PlotQA`) feed pre-cropped standalone charts; lecture videos embed small charts beside bullet points, lecturers, and slide headers, requiring fast **localization and early exit** rather than running a `3B` generator on every video frame.

---

## Phase 2: `chart_processor` v1 Architecture & The 4 GB RTX 2050 Pivot

### 2.1 Hardware & Architectural Choices Considered

To make chart processing runnable on a `4 GB` RTX 2050 laptop without breaking co-resident subsystems, three foundational architectural choices were evaluated and settled during the Nov 20–21, 2026 build:

1. **Disjoint 2-Model Classifier + Localizer vs. Single-Pass Detector + Early Exit:**
   - *Rejected Choice:* Running a binary chart classifier followed by a separate bounding-box regressor. That duplicates vision-backbone passes on positive frames while wasting inference when `70–85%` of lecture frames are text/talking-head slides.
   - *Chosen Architecture:* **`YOLOLayoutDetector` (`yolov8n_doclaynet.pt`) single-pass localization** (`Picture` / `Table` classes) with **strict Early Exit** (`has_figure = False`) when zero candidate bounding boxes exceed `det_conf = 0.45`, skipping all downstream VLM execution on negative slides.
2. **Co-Resident vs. Standalone Package:**
   - *Chosen Architecture:* Decoupled `chart_processor/` into an installable Python package with four bounded stages — **`FrameCurator`** → **`Detector`** → **`Extractor`** → **`SchemaBridge`** (`summary`, `chart_type`, `structured_data`, plus optional `BAAI/bge-small-en-v1.5` `384-d` semantic vectors) — communicating via a deterministic schema contract.
3. **VRAM Budget & Multi-Backend Extractor Design (`3B` Disqualified):**
   - Applied a strict **70% VRAM safety ceiling (`2,867 MB` on 4 GB RTX 2050)** via `torch.cuda.set_per_process_memory_fraction(0.70)` plus `torch.cuda.empty_cache()` teardown.
   - Replaced `ChartGemma (3B)` with three VRAM-bounded extractor backends sized via **two-tier CPU-side resizing** (`detection_max_size = 640`, `extraction_max_pixels = 589,824` [`768×768`], holding VLM patch tokens `< 1,000`):
     - `Qwen2-VL-2B-Instruct` (`4-bit NF4` BitsAndBytes, `~1,800 MB` VRAM) — primary rich-JSON extractor.
     - `SmolVLM-500M-Instruct` (`~1.1 GB` FP16) — lightweight vision-language fallback.
     - `google/deplot` (`~850 MB` FP16) — deterministic table linearization fallback.

### 2.2 Slide Validation Suite & Critical Stabilization Fixes

The v1 package was verified against **`4` realistic `1376×768` / `1408×768` classroom slide fixtures** in `Test_Sample/` plus **`32` mocked unit tests**:

| Test Fixture (`Test_Sample/`) | Visual Layout & Difficulty | `YOLOLayoutDetector` Result | Normalized Bounding Box | V1 Pipeline Outcome |
| :--- | :--- | :--- | :--- | :--- |
| **`image_63937654.jpg`** | *Global Renewable Energy Growth* slide with right-side Bar Chart + text bullets | **`BAR_CHART`** (`92%` conf in imprinter HUD) | `L:69.2% T:12.3% W:23.1% H:39.8%` | Extracted structured chart schema (`4/4` slide check pass) |
| **`image_b973d7c2.jpg`** | *The Normal Distribution* classroom slide with right-side Bell Curve (`μ, ±1σ, ±2σ`) & lecturer occluding bottom bullet | **`LINE_PLOT`** (`Picture` isolated cleanly) | `L:68.8% T:11.7% W:23.3% H:31.2%` | Extracted line-plot structure while ignoring lecturer & text |
| **`image_422c66db.jpg`** | *Basic Genetics* dense text-only slide (zero visuals) | **Early Exit (`has_figure = False`)** | `—` | Skipped extractor (`0 ms` VLM spend) |
| **`image_afb1460a.jpg`** | *Clean Energy Pathways* structured comparison tabs & cards (zero plots) | **Early Exit (`has_figure = False`)** | `—` | Skipped extractor (`0 ms` VLM spend) |

Three environment bugs were also resolved during Phase 2 stabilization:
- **CUDA-vs-CPU PyTorch wheel collision:** Plain `pip install` resolved CPU-only `torch`; pinned `--index-url https://download.pytorch.org/whl/cu121` in installation docs.
- **Hugging Face offline stall (`local_files_only`):** Prevented indefinite Hub hangs by inspecting the local cache first and enforcing fallback exceptions when shards are incomplete.
- **Relative output path pollution:** Anchored CLI debug/artifact dumps to `PROJECT_ROOT / "output"` instead of polluting the caller's arbitrary working directory.

---

## Phase 3: CPU-Only Constraint, `>= 5 FPS` Target & Detector Evolution

When transitioning from static slide prototyping to full **lecture video scanning (`30–60 min` videos)**, deployment constraints tightened further: the runtime environment frequently lacked an active CUDA path (`CUDA Available: False`, running on **Intel i5-13420H CPU**), and the target video throughput ceiling was set at **`>= 5.0 FPS` end-to-end** (`<= 200 ms` average wall budget per sampled frame).

### 3.1 Phase 3A: Component-Level CPU Profiling (`Test_Sample/`, 4 Slides)

Before selecting a video architecture, each Phase 2 module was instrumented on the i5-13420H CPU (`torch 2.15.0+cpu`):

| Measured Operation (`Test_Sample`, CPU Only) | Latency (`ms`) | Equivalent Throughput | Notes & Root-Cause Attribution |
| :--- | :---: | :---: | :--- |
| **`Pipeline.__init__` (Cold Start)** | `2,192.0 ms` | `—` | One-time ONNX/PyTorch model load |
| **`FrameCurator` (Single Static Image)** | `0.0 – 0.4 ms` | `> 2,500 FPS` | Negligible overhead on single-frame path |
| **`FrameCurator` (`7`-Frame Temporal Window)** | `526.5 ms` | **`1.90 FPS`** | `auto_fallback_temporal_median` pixel blending across 7 buffered frames |
| **`YOLOLayoutDetector` (`image_63937654` Bar Chart)** | `42.8 ms` | **`23.40 FPS`** | Fast `640px` single-pass box regression |
| **`YOLOLayoutDetector` (`image_422c66db` Text Slide)** | `49.4 ms` | **`20.20 FPS`** | Warm early-exit end-to-end: **`55.7 ms` (`17.96 FPS`)** |
| **`YOLOLayoutDetector` (`image_afb1460a` Text Tabs)** | `56.6 ms` | **`17.70 FPS`** | Warm early-exit end-to-end: **`58.4 ms` (`17.13 FPS`)** |
| **`YOLOLayoutDetector` (`image_b973d7c2` Bell Curve)** | `84.1 ms` | **`11.90 FPS`** | Slide w/ human occlusion + dense text |
| **Full Positive Slide (`image_63937654` / `image_b973d7c2`)** | **`829.9 – 840.8 ms`** | **`1.19 – 1.21 FPS`** | **`546.8–592.4 ms`** wasted retrying incomplete local `Qwen2-VL` cache + **`~170–195 ms`** disk I/O (real CPU `Qwen2-VL-2B` generation would take tens of seconds to minutes per crop) |

![Phase 2 / 3A CPU Component Profiling and VLM Bottleneck](./assets/chart_phase2_pipeline_profiling.png)

> **Key Architectural Pivot (Phase 3A):** `YOLOv8n-DocLayNet` already runs at **`11.9–23.4 FPS` on CPU**, comfortably clearing the `5.0 FPS` target. All sub-5 FPS bottlenecks came from **running heavy extraction/curation synchronously per frame**. The pipeline therefore pivoted to a **two-phase video design**: (1) scan sampled frames at `>= 5 FPS` with scene-change caching + fast layout/zero-shot detection, merge consecutive positive detections into temporal **chart segments**, and (2) invoke heavy structured extraction **only once per deduplicated segment**.

---

### 3.2 Phase 3B: Detector Architecture Shootout Across Real Lectures (`5` Videos = `153.11 min`)

Next, the team assembled a challenging **`153.11 min` (`2.55 hr`) real-world lecture corpus** (`854×480` YouTube math/CS videos containing **`665` manually curated true-positive chart frames** and **`3,930` negative frames** across **`4,595` sampled frames @ `2.0s`**):

| Video Title (YouTube STEM Corpus, `854×480`) | Duration | Native FPS / Res | Sampled Frames (`@2.0s`) | Curated Chart Truth | Domain Challenge |
| :--- | :---: | :---: | :---: | :---: | :--- |
| 1. `What Does the Riemann Hypothesis ACTUALLY Mean-.mp4` | `57.41 min` (`3,444.6s`) | `30.00 fps`, `854×480` | `1,722–1,723` | **`480`** TP frames | Dark-background prime counting / zeta animations + long static holds |
| 2. `The last IMO problem AI could not solve.mp4` | `51.92 min` (`3,115.1s`) | `30.00 fps`, `854×480` | `1,558` | **`185`** TP frames | Mixed bar benchmarks, proof slides, geometric cube/grid puzzles |
| 3. `Why Nobody Teaches Matrices Like This.mp4` | `18.60 min` (`1,115.7s`) | `30.00 fps`, `854×480` | `558` | **`0`** TP frames | Vector transformation grids, parallelograms, handwritten equations |
| 4. `-No-one was close to solving The Riemann Hypothesis- - Numberphile.mp4` | `18.75 min` (`1,125.1s`) | `25.00 fps`, `854×480` | `563` | **`0`** TP frames | Pure brown paper + marker talking-head lecture (zero charts) |
| 5. `Is 11122233444 a perfect square- Jane Street's Number Cross 4.mp4` | `6.43 min` (`385.9s`) | `30.00 fps`, `854×480` | `193` | **`0`** TP frames | Crossnumber logic grids resembling tables |

Four detector architectures were benchmarked head-to-head on CPU (`Riemann` + `Numberphile` zero-chart control):

| Detector Strategy | Sampling Interval | Numberphile (`0` Charts Truth) Flagged Frames & FP Rate | Riemann Animation (`57.41 min`) Flagged Frames | CPU Detect / Unique Speed | End-to-End Stream Speed | Verdict & Root Cause |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **1. `yolov8n.pt` (COCO) + OpenCV `_heuristic_chart_detection`** | `--skip 29` (`~1.0s`) | **`570 / 938` (`60.77%` FP)** | `1,255 yes / 2,190 no` (`3,445` fr) | `16.03 – 16.83 FPS` (`59–62 ms`) | `6.46 – 10.67 FPS` | **Rejected:** OpenCV `gray > 180` + skin saturation triggered massive false positives on Numberphile paper/faces and dropped wide dark-mode curves (`bw > 0.85*w`). |
| **2. `yolov8n_doclaynet.pt` (`Picture` / `Table`, heuristic disabled)** | `--interval 1.5s` | **`39 / 741` (`5.26%` FP)** | `1,145 yes / 1,152 no` (`2,297` fr) | `12.20 – 16.83 FPS` (`59–82 ms`) | `4.61 – 9.34 FPS` | **Better (-91% FP):** Eliminated chalkboard/talking-head FPs cleanly, but `DocLayNet` `Picture` still flagged non-chart web logos & paper scraps (`5.26%` FP). |
| **3. `PP-DocLayoutV3` (`DETR` Document Layout Transformer)** | `--interval 1.5s` (stopped early) | *Too slow for full video run* (`0%` sample) | Stopped `>10 min` at `1,647 / 2,297` fr (`637 yes / 1,467 no`) | **`~1.25 FPS`** (`738.9–1,193.5 ms` @ `640×640`; `1,271.9 ms` @ `800×800`; GPU `fp16` `12.8 FPS` vs Two-Stage `29.7 FPS`) | `< 1.3 FPS` (Cancelled) | **Rejected for CPU:** Transformer latency `6×–8×` slower than CPU budget; shrinking to `480×480` (`611.7–729.0 ms`) dropped confidence on test `slide_bar` from `0.68` to `0.40`. |
| **4. `TwoStageChartDetector` (`DocLayNet`/COCO + full-frame fallback → `TinyCLIP-ViT-40M` + Scene Gate `160×90`)** | `--interval 1.5s` | **`1 / 741` (`0.13%` FP!)** | `737 yes / 1,560 no` (`596` unique / `1,701` cached = **`74.1%` hit**) | **`8.63 – 10.02 FPS`** unique (`99.8–115.9 ms`) | **`12.87 FPS`** (`Riemann`), `4.58 FPS` (`Numberphile`, low `2.7%` cache hit) | **SELECTED:** Cut Numberphile FPs to **`1` frame (`0.13%`)** while achieving **`12.87 FPS`** CPU stream throughput on Riemann via scene-change gating (`MAD < 0.008`, `diff < 0.015`). |

![Phase 3B Detector Architecture Trade-Off: CPU Speed vs False-Positive Rate](./assets/chart_phase3a_detector_fp_speed.png)

> **Why `TwoStageChartDetector` Worked:** Instead of trusting `YOLOv8n-DocLayNet`'s generic `Picture` box blindly (or incurring heavy Transformer latency), Stage 1 cheaply proposes candidate layout crops (`640px` `DocLayNet` + COCO + full-frame fallback for unframed full-screen animations), and Stage 2 scores only unique candidate crops against contrastive chart/non-chart prompts using **`WKCN/TinyCLIP-ViT-40M-32-Text-19M-LAION400M`** at `~50–73 ms` (`13.7–21.0 FPS`).

---

### 3.3 Phase 3C: Zero-Shot `TinyCLIP` Prompt Engineering Across All 5 Full Videos (`4,595` Frames @ `2.0s`)

With `TwoStageChartDetector` running at **`2.0s` sampling** across all 5 full videos (`153.11 min`), remaining false positives came from **mathematical geometry lookalikes**: linear algebra transformation grids (`Matrices`), 3D cube geometry diagrams (`IMO`), and `4×4` Number Cross grids (`NC4`). Rather than adding heavy downstream models, three prompt iterations were tested at **`~0 ms` extra inference cost**:

- **`v1` (Initial Two-Stage):** Basic positive chart vs. portrait/blackboard negative prompts. Flagged `119` grid frames on `Number Cross 4`, `1,015` geometry/proof frames on `IMO`, and `229` vector/grid frames on `Matrices`.
- **`v2` (`+ DIAGRAM/GRID` & `MATRIX/FORMULA` Negative Prompts):** Added competing semantic negative labels targeting mathematical crossnumber grids and matrix/equation layouts. Spot checks confirmed instant separation: `IMO/frame_007081` (3D cube) scored **`0.865` diagram vs. `0.044` chart**; `Number Cross 4` scored **`0.80` diagram**; `Matrices/661` scored **`0.95` formula**. False flags plunged **`-91.6%` on `Number Cross 4`** (`119 → 10`) and **`-77.6%` on `IMO`** (`1,015 → 227`).
- **`v3` (`+ Vector-Grid Refinement` + Segment Merging, Final `DEFAULT_PROMPTS`):** Added `"vector arrows on a grid"` and `"linear transformation parallelogram"` negatives plus temporal gap merging (`Segments`), trimming `Matrices` further (`229 → 155 → 132`, `-42.4%` vs `v1`) while keeping `Riemann` recall intact (`487 yes`, `28` clean segments vs. `480` curated TP frames).

| Video (`2.0s` Sampling, `4,595` Total Frames) | Curated TP Truth | `v1` Flagged Frames | `v2` Flagged Frames | `v3` Final Flagged Frames | Merged Segments (`v3`) | `v1 → v3` Noise Reduction |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Matrices` (`558` fr, `18.60 min`)** | `0` | `229` | `155` | **`132`** *(overlapping vector plots & grids)* | `37` *(earlier split)* | **`-42.4%`** |
| **`Number Cross 4` (`193` fr, `6.43 min`)** | `0` | `119` | `10` | **`10`** | `4` | **`-91.6%`** |
| **`Numberphile` (`563` fr, `18.75 min`)** | `0` | `1` | `1` | **`1`** | `1` | **`0.18%` FP** |
| **`IMO Proof` (`1,558` fr, `51.92 min`)** | `185` | `1,015` | `227` | **`235`** (`task-648`) | `32` (`43` raw pre-merge) | **`-76.8%`** |
| **`Riemann` (`1,722–1,723` fr, `57.41 min`)** | `480` | `553` | `481` | **`487`** (`task-648`) | `28` (`30` earlier merge) | Tracked truth (`487` vs `480`) |

![Phase 3C Iterative Zero-Shot TinyCLIP Prompt Refinement Across 5 Videos](./assets/chart_phase3b_zeroshot_refinement.png)

---

### 3.4 Phase 3D: Supervised Head Overfitting Audit (`tinyclip_chart_head.pt`) — Rejected!

Because residual FPs still appeared in `Matrices` (`132` frames) and `IMO` (`235` vs `185`), the team tested training a **supervised classification head (`tinyclip_chart_head.pt`)** on extracted `TinyCLIP` image embeddings (`4,425` curated frames across the 5 videos: `665` positives, `3,760` negatives; extracted in `520.2s` on RTX 2050, linear head trained in `589.9 ms`).

Initially, **all-5 in-sample metrics looked deceptively near-perfect**:
- **Linear Probe (`th = 0.50`):** `TP = 664 / 665` (**`99.8%` Recall**), `FP = 21 / 3,760` (**`96.9%` Precision**).
- **2-Layer MLP (`th = 0.50`):** `TP = 665 / 665` (**`100.0%` Recall**), `FP = 6 / 3,760` (**`99.1%` Precision**).
- **Blended 5-Video GPU Run (`0.5 * zero_shot + 0.5 * head`, `10.98–19.11 FPS`):** Cut flagged counts to `Matrices = 14`, `NC4 = 2`, `IMO = 195`, `Riemann = 490`, `Numberphile = 0`.

Before shipping the trained weights, however, the team insisted on running **Leave-One-Video-Out Cross-Validation (LOVO CV)** plus an **Out-of-Distribution (OOD) white-slide sanity check** on `Test_Sample/image_b973d7c2.jpg`:

| Evaluation Split | Linear Head Score / Recall | 2-Layer MLP | Pure Zero-Shot `TinyCLIP` | Diagnosis |
| :--- | :---: | :---: | :---: | :--- |
| **In-Sample All-5 Videos (`4,425` fr)** | `99.8%` R (`664/665`), `96.9%` P | `100.0%` R (`665/665`), `99.1%` P | High Recall (retained domain bias `= 0`) | **Mirage:** Memorized the dark video backgrounds of `Riemann` & `IMO`! |
| **LOVO Held-Out `Riemann`** | **`55.2%` Recall** (`265 / 480` TP, `98.1%` P) | Overfit harder to non-Riemann style | Consistent across unseen dark plots | Missed **`215` real Riemann charts** (`44.8%` FN!) |
| **LOVO Held-Out `IMO`** | **`33.0%` Recall** (`61 / 185` TP, `74.4%` P) | Overfit harder | Consistent | Missed **`124` real IMO bar charts** (`67.0%` FN!) |
| **LOVO Held-Out Negatives** | `Matrices FP = 44`, `NC4 FP = 4` | `—` | Prompt-tunable at `0 ms` | Failed to generalize cleanly on unseen grids |
| **OOD White Classroom Slide (`Test_Sample/image_b973d7c2.jpg`)** | **`p = 0.265` (< `0.50` FAIL!)** *(Bar slide `image_63937654`: `0.856`)* | Rejected | **`p = 0.895` PASS!** *(Bar slide: `0.909`)* | **Catastrophic Dark-Mode Overfitting:** 100% of training positives were dark-background YouTube videos, causing the trained head to reject standard white lecture slides! |

![Phase 3D Why Supervised Head Fine-Tuning Was Rejected (LOVO CV & OOD Slide Failure)](./assets/chart_phase3c_lovo_overfit_test.png)

> **Engineering Decision:** `tinyclip_chart_head.pt` was **strictly rejected and reverted** in [`two_stage.py`](../chart_processor/src/chart_processor/modules/detector/two_stage.py). Pure zero-shot `TinyCLIP-ViT-40M` with engineered contrast prompts preserves domain-agnostic recall across both dark YouTube animations and bright white university lecture slides.

---

## Phase 4: CPU Segment Verifier & Native Extraction Engine Selection

Once `TwoStageChartDetector` cleanly segmented videos at **`>= 5 FPS`**, Module 3 needed a **CPU-viable structured extractor** (`< 5.0 s / segment` practical ceiling) and optionally a lightweight segment verifier to replace GPU VLMs.

### 4.1 Phase 4A: Generative VLM & Multimodal Verifier Evaluation on CPU

Three heavy vision-language models plus one segment-level verifier were benchmarked directly on the i5-13420H CPU:

| Candidate Model | Role Tested | CPU Benchmark Corpus | Measured Latency (CPU) | Accuracy / Qualitative Observation | Decision |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **`google/deplot` (`282M`, `2.26 GB`)** | Table-to-Markdown Extractor | `4` CPU frames | **Hung `> 180 s` (`> 45 s/fr`)** | Killed after `180 s` timeout without finishing 4 frames | **Rejected** (unusable on CPU without batch GPU) |
| **`SmolVLM-256M-Instruct`** | CPU VLM Classifier / Extractor | `5` hard CPU frames (`imo_bar_tp`, `imo_k2_fp`, `mat_grid_fp`, etc.) | Load `40.75 s`; **`24.93–29.10 s/fr`** (**`26.91 s` mean**) | **`2/5` reliability:** Hallucinated `"The chart is a bar chart."` on `imo_k2_fp` & `"Bar chart."` on `mat_grid_fp`, while answering **`"False."`** on true `imo_bar_tp`! | **Rejected** (`27s/fr` breaks budget + hallucinated labels) |
| **`Qwen2-VL-2B-Instruct`** | Primary Rich-JSON VLM | `Test_Sample` | Incomplete shards (`~1.5–4+ min/seg` inferred CPU) | Viable ONLY on `>= 4 GB` CUDA GPU in 4-bit NF4 | **Retained as GPU-only option**, bypassed on CPU |
| **`SigLIP-2 Base` (`siglip2-base-patch16-224`)** | Per-Segment Binary Verifier | `8` frames (`5` hard + `3` slides) + **`5` full videos (`667.14 s`)** | **`297.1 – 415.6 ms / seg`** | Hard TPs: `imo_bar_tp=0.933`, `rie_plot_tp=0.987`; FPs: `0.054–0.271`; `Test_Sample`: `0.684–0.767`. Rejected **`40 / 100`** raw segments across 5 videos (`IMO 32→20`, `Matrices 35→11`, `NC4 4→2` @ `11.31 FPS --no-debug`, `Riemann 28→25`, `NP 1→0`). | **Optional Flag (`verify_segments: false` default)** to honor clean core `TinyCLIP` + native Module 3 scope |

![Phase 4A CPU Segment Extractor & Verifier Latency vs Reliability](./assets/chart_phase4a_cpu_extractors_verifiers.png)

---

### 4.2 Phase 4B: 10-Image Native CPU OCR & Geometry Shootout

With CPU VLMs disqualified, the team architected a **deterministic native extraction engine** (`native-ocr`) under `chart_processor/modules/native_extractor/` combining three lightweight CPU primitives:
1. **`cv_geometry.py` (`OpenCV`):** Connected-component / morphological axis & plot-box detector, tick-location anchor mapper (`Y-left`, `X-bottom`), HSV dominant-series palette extractor, and bar-geometry tie-breaker (horizontal/vertical bars, grid lines).
2. **`subtype_classifier.py` (Shared `TinyCLIP-40M`):** Zero extra model load! Reuses the `TinyCLIP` image encoder already loaded by Stage 2 (`pipeline._sync_shared_clip`) to classify **`7` chart subtypes** (`line_plot`, `bar_chart`, `scatter_plot`, `pie_chart`, `area_chart`, `box_plot`, `heatmap`) at **`~44.5 ms` (`22.48 FPS`)** combined with OpenCV geometry.
3. **`ocr_backends.py` (Pluggable CPU OCR):** Benchmarked on **`10` curated `854×480` ground-truth charts** (`5 IMO` bar/benchmark plots + `5 Riemann` mathematical curve/area plots; raw JSON logged in gitignored `helper/output/native_extraction_benchmark_10.json`, `onnxruntime 1.32.0` CPU):

| Engine Benchmarked (`10` Curated Charts, `854×480`) | Mean CPU Latency (All `10`) | Steady-State Latency (`Images 2–10`) | Throughput (`FPS`) | Mean Tokens / Chart | Subtype / Optical Extraction Quality | Final Selection |
| :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| **`winocr` (`Windows.Media.Ocr`)** | **`17.3 ms`** | **`16.9 ms`** | **`57.84 FPS`** | `6.9` tok | Ultra-fast, zero memory footprint — **but drops critical mathematical formulas, small axis ticks, and vertical/rotated Y-labels**. | **Optional `--ocr-backend winocr` fallback** |
| **`OpenCV + TinyCLIP-40M`** *(Geometry + Subtype)* | `44.5 ms` | `—` | **`22.48 FPS`** | `N/A` | **`8/10` raw subtype** accuracy (`2` bar+arrow slides resolved afterward by adding OpenCV bar tie-breaking). | **Core Structural Engine (always active)** |
| **`OnnxTR` (`ONNX DocTR`)** | `848.2 ms` | `848.5 ms` | `1.18 FPS` | **`13.8` tok** | High token count, but **corrupts dark-background mathematics** and pulls spurious background grid artifacts. | **Rejected** |
| **`RapidOCR` (`PP-OCRv4` ONNX)** | `1,358.1 ms` | `1,322.3 ms` | `0.74 FPS` | **`13.7` tok** | Cleanly decodes mathematical expressions (`N=k2`, `nπ(x)`, `J(x)=li(x)`), axis ticks, AND rotated Y-labels (`value`, `In(x)`). | **Selected Default (`native-ocr`)** |

![Phase 4B 10-Image Native CPU OCR and OpenCV Geometry Benchmark](./assets/chart_phase4b_native_ocr_10img.png)

Four production hardening fixes were applied immediately after inspecting the initial 10-chart & video `segments.json` dumps:
1. **`_is_noise_token` CJK artifact filter:** Filtered bogus `1–2` character CJK glyphs (`"二"`, `"区"`) emitted by `PP-OCRv4` on dotted/dashed lines (`Riemann` plots).
2. **Rotated-Y strip clamp & line/scatter guard:** Constrained left-edge rotated OCR strips to `x in [0 : plot_box[0]]` and gated vertical rotation only to `line_plot`/`scatter_plot` with **`>= 2` Y-ticks**, eliminating hallucinated `"Pr( Pr"` axis labels while preventing the top Y-tick (`"30"`) from leaking into `title`.
3. **Strict `text_synthesizer.py` Key Check:** Fixed `extracted["categories"]` schema mismatch when synthesizing search summaries from native extractor JSON.
4. **Dedicated `video/ingestor.py` & `DebugReporter`:** Replaced Python OpenCV frame seeking on long streams with **`FFmpeg` pipe decoding** (`2.0s` / `0.5 FPS` uniform sampling + `160×90` scene-change gate) and decoupled expensive PNG collage/box annotation behind `--debug` (`paths.debug: false` default).

---

## Phase 5: End-to-End CPU Validation Across `8` Diverse Videos (`160.42 min`)

To verify that the concluded default stack (`--device cpu -m two-stage --no-verify --extract --extractor native-ocr --debug`) generalizes beyond development videos without touching hyperparameters, it was evaluated end-to-end across **`8` distinct YouTube videos totaling `160.42 minutes` (`4,812` sampled frames)** spanning mathematical animation, theorem proofs, ML statistics, evolutionary simulation, dynamical chaos, programming explainers, 4D geometry sketches, and MIT campus tours.

### 5.1 Phase 5A: Full-Length Lecture Throughput & Segment Extraction (`5` Videos = `154.26 min`)

All runs below executed on **CPU only with `--debug` frame/collage image dumps enabled** *(local debug artifacts archived off-repo and in gitignored `helper/output/`)*:

| Full Lecture Video | Duration & Native Res | Sampled Frames (`@2.0s`) | Unique / Cached (`Hit %`) | Stage 1 YOLO FPS (`ms/uniq`) | Stage 2 TinyCLIP FPS (`ms/cand`) | Flagged Frames (`Yes / No`) | Merged Segments | `native-ocr` (`ms/seg` / Total) | Total Wall Time | End-to-End Stream FPS |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. `IMO Proof`** (`The last IMO problem...`) | `51.92 min`, `854×480` | `1,558` | `1,068` / `490` (**`31.45%`**) | `8.76 FPS` (`114.2 ms`) | `14.32 FPS` (`69.8 ms`) | `235 / 1,323` | **`32`** | `2,157.3 ms` (`69.03 s`) | `271.94 s` | **`5.73 FPS`** ✔ |
| **2. `Riemann Anim.`** (`What Does the Riemann...`) | `57.41 min`, `854×480` | `1,722` | `523` / `1,199` (**`69.63%`**) | `7.83 FPS` (`127.7 ms`) | `13.67 FPS` (`73.2 ms`) | `487 / 1,235` | **`28`** | `3,034.4 ms` (`84.96 s`) | `200.35 s` | **`8.59 FPS`** ✔ |
| **3. `StatQuest ROC`** (`ROC and AUC Clearly...`) | `16.28 min`, `854×480` | `488` | `175` / `313` (**`64.14%`**) | `11.54 FPS` (`86.7 ms`) | `19.88 FPS` (`50.3 ms`) | `347 / 141` | **`24`** | `1,780.2 ms` (`42.73 s`) | `71.05 s` | **`6.87 FPS`** ✔ |
| **4. `Primer Nat. Sel.`** (`Simulating Natural...`) | `10.00 min`, `854×480` | `300` | `171` / `129` (**`43.00%`**) | `9.68 FPS` (`103.4 ms`) | `20.99 FPS` (`47.6 ms`) | `114 / 186` | **`6`** | `1,831.6 ms` (`10.99 s`) | `39.36 s` | **`7.62 FPS`** ✔ |
| **5. `Veritasium Log.`** (`...the logistic map`) | `18.65 min`, **`854×364`** | `559` | `494` / `65` (**`11.63%`**) | `10.31 FPS` (`97.0 ms`) | `17.18 FPS` (`58.2 ms`) | `150 / 409` | **`16`** | `3,768.1 ms` (`60.29 s`) | `132.32 s` | **`4.22 FPS`** *(below `5.0`)* |
| **Corpus Total (`5` Full Lectures)** | **`154.26 min`** | **`4,627`** | **`2,431` uniq / `2,196` cached (`47.46%`)** | **`7.83–11.54 FPS`** | **`13.67–20.99 FPS`** | `1,333 / 3,294` | **`106` segs** | `1,780–3,768 ms/seg` | `715.02 s` (`11.9m`) | **`6.47 FPS` aggregate** |

![Phase 5A End-to-End CPU Throughput Across 5 Diverse Lecture Videos](./assets/chart_phase5a_e2e_5videos_cpu.png)

**Honest Audit of Phase 5A Findings & Remaining Edge Cases:**
- **`4/5` lectures exceeded the `5.0 FPS` target end-to-end on CPU (`5.73–8.59 FPS`)**, including full `RapidOCR` extraction on all `106` segments and PNG collage debug dumps (`154.26 min` of lecture processed in `11.92 min` total wall time — **`12.9×` faster than real time**).
- **Why `Veritasium Logistic Map` dipped to `4.22 FPS`:** Two simultaneous worst-case conditions occurred: (1) continuous camera panning kept scene-cache hit rate at just **`11.63%`** (`494/559` frames forced through YOLO), and (2) text-dense scanned paper frames drove `PP-OCRv4` extraction latency up to **`3,768.1 ms / segment` (`60.29 s` total)** compared to `1.78–1.83 s/seg` on clean slide plots. On the qualitative audit side, `frame_022359.jpg` (`conf=0.87`) boxed subplots A & B inside a scanned paper frame while recovering rotated `y="ERG (μV)"` and `x="Contrast"`, and `frame_009651.jpg` (`conf=0.99`) recovered `title="Population vs Time, growth rate: 3.759816"`; the main logged error was **one Mandelbrot fractal false positive (`frame_017983.jpg`, `conf=0.52`)** classified as `scatter_plot` (`title='3'`) despite having `0` axes and `0` numeric ticks (bypassing `_assess_chart_likelihood`, whose `non_chart_pred` list checked `equation`/`diagram`/`other`).
- **`StatQuest ROC & AUC` RapidOCR spacing quirk:** White slides and ROC curves localized cleanly (`frame_001440.jpg` at `conf=1.00`, `frame_018103.jpg` at `conf=0.95`), though `PP-OCRv4` occasionally dropped spaces on tightly-kerned sans/comic fonts (`"TruePositiveRate"`, `"Thisgreendiagonal lineshowswherethe"`, `"Let'sstartwithsomedata.."`), and long callouts sitting close to axes appended into `y_axis_label` or `title` (`frame_015346.jpg`).
- **`Primer Natural Selection` split-screen separation:** `frame_003481.jpg` (`conf=0.99`) tightly isolated the right-hand step plot (`Categories: Days`) while excluding the 3D simulation arena on the left, and creature-only shots (`no/frame_000061.jpg`) went cleanly to `no/`.

**Human-Verified Precision & False-Positive Audit (`5` Full Lectures = `4,627` Sampled Frames):**

| Full Lecture (`two-stage --no-verify`) | Flagged `yes` | Verified `TP` | Verified `FP` (`FP%` of Non-Chart Frames) | Precision | Missed vs. Curated `FN` / Audit Note |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **1. `IMO Proof`** (`1,558` fr, `185` curated TP) | `235` | **`177`** | **`58`** (`58 / 1,373` = **`4.22%`**) | `75.32%` | `8 / 185` (`95.68%` curated Recall) |
| **2. `Riemann Anim.`** (`1,722` fr, `480` curated TP) | `487` | **`463`** | **`24`** (`24 / 1,242` = **`1.93%`**) | **`95.07%`** | `17 / 480` (`96.46%` curated Recall) |
| **3. `StatQuest ROC`** (`488` fr) | `347` | **`347`** | **`0`** (**`0.00%`**) | **`100.00%`** | All `347` `yes/` valid (loose bbox tolerated for navigation; `no/` uncurated) |
| **4. `Primer Nat. Sel.`** (`300` fr) | `114` | **`114`** | **`0`** (**`0.00%`**) | **`100.00%`** | All `114` `yes/` valid (loose bbox tolerated; `no/` uncurated) |
| **5. `Veritasium Log.`** (`559` fr) | `150` | **`141`** | **`9`** (`9 / 418` = **`2.15%`**) | **`94.00%`** | Invalid: `frame_017983` fractal + `021100`, `021220–021579` waveforms (`no/` uncurated) |
| **5-Lecture Aggregate (`4,627` fr)** | **`1,333`** | **`1,242`** | **`91`** (`91 / 3,360` = **`2.71%`**) | **`93.17%`** | Combined w/ Phase 5B (`8` videos, `4,812` fr): **`97 / 3,541` (`2.74%` FP)** |

---

### 5.2 Phase 5B: Out-of-Sample Non-Chart & Adversarial Validation (`3` Videos = `6.16 min`)

To stress-test false positives outside math lectures, the unmodified CPU pipeline was run on **`3` short (`< 5 min`) unseen YouTube videos (`6.16 min` total, `185` sampled frames @ `2.0s`)** dominated by code editors, live UI graphics, abstract 4D geometry sketches, CAD scenes, and live-action campus footage:

| Unseen Test Video (Adversarial Stress Suite) | Duration | Sampled Frames | True Chart Frames Present (Manual Audit) | Flagged Frames (`Yes / No`) | Measured False-Positive Rate | True-Negative Accuracy | CPU Wall Time / FPS | Error Breakdown & `0-Tick / 0-Token` Structural Opportunity |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`Python_in_100_Seconds`** | `2.39 min` | `72` | **`4` frames (`3` real embedded charts)** | `7 / 65` (`4` segs) | **`3 / 68` (`4.41%`)** | **`95.59%`** | `16.51 s` (**`4.36 FPS`**) | **Unexpected Success:** Detected all `3` real charts embedded in the video (TIOBE index line chart `11.27%`, Matplotlib 3-panel subplot, TensorFlow Playground curve); only `3` frames (`1` code/benchmark seg) were false positives. |
| **`There_is_no_Fourth_dimension`** | `2.04 min` | `61` | **`0`** *(4D projection sketches)* | `2 / 59` (`2` segs) | **`2 / 61` (`3.28%`)** | **`96.72%`** | `10.52 s` (**`5.80 FPS`**) | Both FPs were `1`-frame isolated detections at low confidence (`0.40–0.43`) with **`0` axis ticks and `plot_box = None`**! |
| **`This_is_MIT`** | `1.74 min` | `52` | **`0`** *(live-action campus + CAD)* | `1 / 51` (`1` seg) | **`1 / 52` (`1.92%`)** | **`98.08%`** | `7.79 s` (**`6.67 FPS`**) | Single `1`-frame 3D CAD wireframe FP (`conf = 0.75`) containing **`0` OCR tokens**! |
| **Combined Adversarial Total (`3` Videos)** | **`6.16 min`** | **`185`** | **`4` real chart fr (`181` non-chart fr)** | **`10 / 175`** (`7` segs) | **`6 / 181` (`3.31%`)** | **`96.69%`** | **`34.82 s` (`5.31 FPS`)** | **Projected improvement:** Filtering extracted segments with `0` numeric ticks and `0` OCR tokens eliminates `3 / 6` FPs (`50%`), cutting combined FP rate to **`1.66%` (`98.34%` TN)**. |

![Phase 5B Out-of-Sample Non-Chart and Adversarial Validation](./assets/chart_phase5b_adversarial_3videos.png)

---

## Final Engineering Conclusion & Current Codebase Status

The Chart/Graph Processor evolved from an idealized `3B` GPU literature winner (`ChartGemma`, incompatible with both the `4 GB` RTX 2050 laptop GPU and CPU-only deployment) into a **production-verified CPU-first video & slide subsystem** built around four empirical takeaways:

1. **Decouple Scanning from Understanding:** Sampling with `FFmpeg` every `2.0s` + a `160×90` scene-change gate (`scene_diff_mad: 0.008`, `scene_diff_pixels: 0.015`, yielding **`47.5%` average cache skip** up to `69.6%` on talks) lets `YOLOv8n-DocLayNet` (`7.8–23.4 FPS`) + zero-shot `TinyCLIP-40M` (`13.7–21.0 FPS`) scan full lectures above **`5 FPS` on CPU**, reserving `~1.4–3.8 s` `RapidOCR` extraction exclusively for deduplicated segments.
2. **Contrastive Zero-Shot Prompts Out-Generalize Small Fine-Tuned Heads:** Training linear/MLP heads (`tinyclip_chart_head.pt`) on `4,425` YouTube frames produced `99.8%` in-sample recall yet collapsed on unseen videos (`33.0%–55.2%` LOVO recall) and white classroom slides (`0.265` fail vs `0.895` zero-shot). Pure zero-shot `TinyCLIP` prompt engineering eliminated up to **`-91.6%`** of geometric false positives at **`0 ms`** runtime penalty while staying domain-invariant.
3. **Avoid Generative VLMs on CPU Segments:** `DePlot` (`>180 s / 4 frames`), `SmolVLM-256M` (`26.91 s/fr` + hallucinated labels), and `Qwen2-VL-2B` cannot meet video budgets on CPU. Pairing `OpenCV` geometry + shared `TinyCLIP` (`44.5 ms`) with `PP-OCRv4` `RapidOCR` (`1,358 ms`, `13.7` math/tick/rotated-Y tokens) achieves reliable schema extraction **`20×–30×` faster** without spawning extra neural backbones.
4. **Verified Codebase & Test Health:** On branch `Chart/Graph-Processor`, **`chart_processor/tests` passes `42 / 42` tests (`50.39 s` latest verification run; `71.34 s` cold baseline; `0` failed, `0` skipped)**, configured via [`default.yaml`](../chart_processor/config/default.yaml) (`device: "cpu"`, `detector_model: "two-stage"`, `extractor_model: "native-ocr"`, `verify_segments: false`, `debug: false`). Note that [`cli.py`](../chart_processor/src/chart_processor/cli.py) defaults `--save-crops` to `false` to keep CLI outputs clean, while `default.yaml` keeps `save_crops: true` for programmatic callers.

### Remaining Open Items & Recommended Next Steps
- **Post-OCR Structural Gate:** Reject candidate segments whose `NativeOCRExtractor` output has zero numeric axis ticks and zero valid OCR tokens (`plot_box=None` or empty text), which Phase 5B showed would eliminate `3/6` remaining non-chart FPs (`3.31% → 1.66%`) at `0 ms` extra compute.
- **CPU Budget Guard for Dense Scanned PDFs:** Cap maximum `PP-OCRv4` text regions per crop or fall back cleanly to `winocr` (`17.3 ms`) on dense scanned historical documents (Veritasium bottleneck `3.77 s/seg`) to guarantee `>= 5.0 FPS` even under `11%` scene-cache hit rates.
- **Backend Alignment (`main` @ `ae79129`):** On `main`, `backend/app/pipeline/ingestion/chart_figures.py` still wraps Phase 2's `YOLOLayoutDetector` (`yolov8n_doclaynet.pt`) + optional VLM (`EXTRACTORS = ("none", "qwen2-vl", "smol-vlm", "deplot")`, `CHART_EXTRACTOR_MODEL="none"` default) alongside `main`'s newly merged `FastVisualSegmenter` (`segmenter.py`) and 720p `PP-StructureV3` `PP-OCRv6_tiny` (`ocr.py`). Updating `chart_figures.py` to `create_detector("two-stage")` + `create_extractor("native-ocr")` (with shared `TinyCLIP` weights) completes integration; see [`docs/chart_handover.md`](./chart_handover.md) §5.4.

---

*AI Assistance Declaration (per `AGENT.md` Section 2.1):*  
`– Antigravity. Gemini 4, Google, Antigravity IDE, accessed December 2, 2026.`  
*(Prompts: project transcript auditing across Chart/Graph engineering sessions, empirical test extraction across 160+ minutes of logged outputs, publication chart plotting, and report synthesis.)*
