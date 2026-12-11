# Chart & Graph Processor Handover Report: Decomposition, Architecture, Pattern Recognition & CLI Design

> **Course:** CS252 – Computational Thinking (AY 2026–2027)  
> **Project:** Prompt-Guided Navigation in Lecture Videos (Group 05)  
> **Branch:** `Chart/Graph-Processor` (handover toward `main` at `ae79129`)  
> **Component:** Visual / Chart & Graph Processor (`chart_processor` v2 CPU Stack → `backend` Ingestion on `main`)  
> **Empirical Evidence Companion:** [`docs/chart_development_report.md`](./chart_development_report.md) · [`chart_processor/README.md`](../chart_processor/README.md) *(v1 guide)* · [`docs/asr_handover.md`](./asr_handover.md)

---

## Executive Summary

Across five engineering phases documented in [`docs/chart_development_report.md`](./chart_development_report.md), the Chart & Graph Processor evolved from a GPU-heavy Week 04 literature proposal (`ChartGemma 3B`, `0` local runs) into a **CPU-first, decoupled video scanner and native OCR/geometry extractor** (`TwoStageChartDetector` + `NativeOCRExtractor` `RapidOCR`), validated across **`4` classroom slides**, **`10` curated STEM chart crops**, and **`8` distinct YouTube lectures/adversarial clips totaling `160.42 minutes` (`4,812` sampled frames)** with **`42 / 42` automated unit and integration tests passing** (`50.39 s`).

This handover translates the current codebase (`Chart/Graph-Processor` branch) into the problem specification and four Computational Thinking pillars needed for downstream retrieval synchronization and production `backend/` convergence on `main`:
1. **Problem Definition:** Bounding the exact visual-navigation problem, inputs, outputs, and measurable pass/fail engineering targets.
2. **Decomposition:** Separating fast, temporally gated video scanning (`2.0s` sampling + scene gate) from once-per-segment chart extraction while retaining the single-slide occlusion curation path.
3. **Abstraction & Architecture:** Encapsulating layout detectors, OCR engines, frame curators, and verifiers behind thin base interfaces and deterministic Pydantic data schemas ([`detection.py`](../chart_processor/src/chart_processor/schemas/detection.py), [`chart_data.py`](../chart_processor/src/chart_processor/schemas/chart_data.py)).
4. **Pattern Recognition:** Stating the **4 pragmatic domain & runtime patterns** that drove development in plain language, appended with their **empirical quantitative receipts from [`chart_development_report.md`](./chart_development_report.md)**.
5. **The Design (CLI & Backend Integration):** Documenting the [`chart-processor`](../chart_processor/src/chart_processor/cli.py) Typer CLI contract, YAML configuration layering, execution recipes, and the delta needed to align `main:backend/app/pipeline/ingestion/chart_figures.py`.

---

## 1. Problem Definition

### 1.1 Problem Statement
In our **Prompt-Guided Navigation in Lecture Videos** system ([`features-specification.md`](./features-specification.md)), speech transcription (`ASR`) and plain slide OCR break down on **visual-anchored and compound queries** (e.g., *"bar chart of accuracy comparison"*, *"orange line plot of prime counting"*, or moments where an instructor says *"look at this curve"* without reading axis labels, legends, or colors aloud).

Running general Vision-Language Models (`ChartGemma 3B`, `Qwen2-VL-2B`, `DePlot`) on every sampled frame exceeds student-laptop budgets (`4 GB` RTX 2050 VRAM cap at `2,867 MB` alongside Whisper ASR, or `CPU-only` Intel `i5-13420H`), while standard object/OCR detectors miss full-screen animations or flood indexes with presenter hands, chalkboards, and mathematical grids.

This module therefore solves **two bounded sub-problems**:
1. **Temporal Chart Localization & Early Exit:** Identify `[start_sec, end_sec]` intervals and normalized `[0, 1]` bounding boxes containing genuine charts, plots, or tables, while rejecting text-only slides (`~71%` of sampled lecture frames) and non-chart visual clutter (presenter occlusion, whiteboards, 3D cubes, crossnumber grids, CAD wireframes).
2. **Structured Visual-to-Text De-Rendering:** Extract structured metadata (`figure_type`, `title`, axis labels, numeric ticks/ranges, series names, color palette, geometric shapes) once per chart segment and compile a flattened `searchable_text` string for downstream BM25 lexical and vector indexing.

### 1.2 Exact Input & Output Contract

* **Inputs ([`cli.py`](../chart_processor/src/chart_processor/cli.py) / [`ChartProcessingPipeline`](../chart_processor/src/chart_processor/pipeline.py)):**
  * **Lecture Video:** `.mp4`, `.mkv`, `.avi`, `.mov`, or `.webm` (validated on `854×480` and `854×364` streams up to `57.41 min` / `~103,337` raw frames), uniformly sampled at `interval = 2.0 s` (`0.5 FPS`).
  * **Slide Image / Frame Batch:** `.png`, `.jpg`, `.jpeg`, `.webp` (`1376×768` / `1408×768` fixtures) or `List[np.ndarray]` (`process_slide_frames`).
  * **Configuration ([`default.yaml`](../chart_processor/config/default.yaml)):** `device: "cpu"` default (or `"cuda"` w/ `gpu_cap: 0.70`), `detector_model: "two-stage"`, `extractor_model: "native-ocr"`, `verify_segments: false`, `scene_diff_mad: 0.008`, `scene_diff_pixels: 0.015`, `detection_max_size: 640`, `extraction_max_pixels: 589824`.
* **Outputs:**
  * **Video Payload (`<output_dir>/<video_stem>/segments.json`):** Run telemetry + `segments[]` array. Each entry holds `start_time` / `end_time` (`HH:MM:SS.mmm`), `start_sec` / `end_sec`, `representative_frame`, `frame_count`, `detector_confidence` (`0.0–1.0`), `bbox` (`[x1, y1, x2, y2] ∈ [0, 1]`), and—when `--extract` is set—`figure` ([`SegmentFigureRecord`](../chart_processor/src/chart_processor/schemas/chart_data.py#L48-L61)) containing `figure_type`, `title`, `data` (`axes`, `data_series`, `visual_cues`, `semantic_summary`), and `searchable_text`.
  * **Single Slide Payload (`<output_dir>/chart_data.json`):** `{segment_id, has_figure, curator, figures: [SegmentFigureRecord...]}` — returns `has_figure: false, figures: []` on negative slides (`Early Exit`).

### 1.3 Measurable Engineering Goals (Pass / Fail Criteria)

| Dimension | Concrete Measurable Goal | Verified Outcome Across Evaluated Corpus |
| :--- | :--- | :--- |
| **Video Scan Throughput** | Scan sampled frames (`@ 2.0 s`) at **`>= 5.0 FPS` end-to-end on CPU** (`>= 10×` faster than video duration; `60 min` lecture in `<= 6 min`). | **`5.73–8.59 FPS`** on `4/5` full lectures (`57.41 min` Riemann finished in `200.35 s`); **`5.31 FPS`** across `3` short clips; panning `Veritasium` at `4.22 FPS`. |
| **Per-Segment Extraction** | Keep CPU extraction **`< 5.0 s / segment`** (`0` VLM timeouts), executing **`O(segments)`** rather than `O(frames)`. | **`~1.40 s/seg`** on `10`-chart suite; `1.78–3.03 s/seg` across `4` lecture decks (`DePlot >180s` & `SmolVLM 26.91s/fr` rejected). |
| **Resource Ceiling** | Run at **`0 MB` VRAM (`cpu` default)** alongside Whisper ASR, or enforce **`<= 70%` VRAM (`<= 2,867 MB` on `4 GB` RTX 2050)** on CUDA. | Default `cpu` shares one `TinyCLIP` load (`_sync_shared_clip`); CUDA enforces `setup_vram_guardrail(0.70)` + `clear_cuda_cache()`. |
| **False-Positive Cap & Recall** | Trigger **Early Exit (`0` extraction)** on text slides, keep **FP rate `<= 5.0%`** on standard/mixed lectures (`>= 95%` curated recall), and tolerate loose segment bounding boxes when timestamps match for search navigation. | **`2.74%` combined FP (`97 / 3,541` non-chart frames)** across all `8` Phase 5 videos (`0.00%` FP on `StatQuest` & `Primer`, `2.15%` `Veritasium`, `1.93%` `Riemann` [`96.46%` R], `4.22%` `IMO` [`95.68%` R], `3.31%` across `3` short clips); animated vector grids (`Matrices` `23.66%`, `NC4` `5.18%`) documented as explicit outliers. |
| **Output Completeness** | Recover chart subtype, axes/ticks (`>= 13` tokens on dense plots vs `~7` baseline OCR), dark-mode math tokens, rotated Y-labels, and colors into `searchable_text` without hallucination. | `RapidOCR` averaged **`13.7` tokens/chart** (incl. `N=k2`, `nπ(x)`, rotated `ERG (μV)` / `Population`); `42/42` unit & integration tests pass. |

---

## 2. Decomposition

### 2.1 Dual-Path Pipeline Decomposition (Video Stream Path vs. Single-Slide Path)

Rather than forcing every sampled video frame through heavy VLM extraction, [`ChartProcessingPipeline`](../chart_processor/src/chart_processor/pipeline.py) decomposes visual processing cleanly by input cardinality:

```text
[Lecture Input]
  │
  ├── Path A — Video Stream Mode (`process_video_file`, CPU-Decoupled Two-Phase Execution)
  │     ├── Stage V1: Interval Frame Ingestion      (modules/video/ingestor.py: FFmpeg pipe @ 2.0s / 0.5 FPS; CV fallback)
  │     ├── Stage V2: Scene-Change Gate             (is_frame_different: 160×90 gray MAD < 0.008 & diff < 0.015 -> copy cached result)
  │     ├── Stage V3: Two-Stage Layout & Filter     (TwoStageChartDetector: YOLOv8n-DocLayNet/COCO/Full-Frame -> zero-shot TinyCLIP)
  │     ├── Stage V4: Temporal Segment Merging      (active_seg: group consecutive hits -> pick highest-confidence rep_frame)
  │     └── Stage V5: Per-Segment Extract & Format  (_finalize_segment: CropManager -> [Optional SigLIP-2] -> NativeOCRExtractor -> segments.json)
  │
  └── Path B — Static Slide / Image-Window Mode (`process_image_file` / `process_slide_frames`)
        ├── Stage S1: Presenter Occlusion Curation  (FrameCurator: YOLOPersonDetector ranking or 7-frame temporal median)
        ├── Stage S2: Detect & Early Exit           (BaseDetector on <=640px frame -> exit immediately if has_figure=False)
        ├── Stage S3: Bounded Crop & Optional Verify(CropManager <=589,824 px [768×768]; optional SigLIP2SegmentVerifier)
        └── Stage S4: Extract & Schema Bridge       (NativeOCRExtractor / VLM -> SegmentFigureRecord -> chart_data.json)

Cross-Cutting Observability (Opt-In Only):
  └── DebugReporter (`paths.debug: false` default) -> writes yes/no annotated frames, collages, & yes.md/no.md only when `--debug` is set.
```

### 2.2 Why Each Sub-Task Exists (Failure Modes Prevented)

| Sub-Task | Responsibility | Failure Mode Prevented (Proven in Tests) |
| :--- | :--- | :--- |
| **V1 FFmpeg Ingestion** ([`ingestor.py`](../chart_processor/src/chart_processor/modules/video/ingestor.py)) | Decode raw `bgr24` frames directly via FFmpeg pipe every `2.0s` | Eliminates slow Python OpenCV sequential `cap.grab()` overhead on hour-long `.mp4` streams. |
| **V2 Scene-Change Gate** (`is_frame_different`) | Compare `160×90` thumbnails and reuse `last_result` when unchanged | Skipped **`47.46%`** of frames across `5` lectures (`69.63%` on `Riemann`, `64.14%` on `StatQuest`). |
| **V3 Two-Stage Detector** ([`two_stage.py`](../chart_processor/src/chart_processor/modules/detector/two_stage.py)) | Stage 1 box proposals + COCO/full-frame fallback; Stage 2 `TinyCLIP-40M` contrastive filter | Cut `Numberphile` false positives from **`60.77%`** (`yolov8n.pt`) → **`5.26%`** (`DocLayNet`) → **`0.13%`** while avoiding `PP-DocLayoutV3`'s `~1.25 FPS` CPU stall. |
| **V4 Temporal Segment Merging** (`active_seg`) | Collapse consecutive positive frames into `[start_time, end_time]` intervals | Runs OCR/extraction **`O(segments)`** (`106` times across `154.26 min`) instead of `O(frames)` (`4,627` times). |
| **S1 Frame Curation** ([`selector.py`](../chart_processor/src/chart_processor/modules/frame_curator/selector.py)) | Pick lowest-occlusion frame or `compute_temporal_median` when presenter stays | Removes instructor occlusion on `image_b973d7c2.jpg` classroom bell curve cleanly on CPU. |
| **V5 / S4 Extraction + JSON Repair** ([`native_ocr.py`](../chart_processor/src/chart_processor/modules/extractor/engines/native_ocr.py), [`json_cleaner.py`](../chart_processor/src/chart_processor/modules/extractor/json_cleaner.py)) | Extract chart subtype, axes, ticks, rotated Y-labels, math tokens, and series palette | Runs `~20×` faster than `SmolVLM-256M` (`26.91 s/fr`) without hallucinating labels; repairs malformed VLM JSON if GPU VLM mode is chosen. |
| **Schema Bridge** ([`validator.py`](../chart_processor/src/chart_processor/modules/schema_bridge/validator.py), [`text_synthesizer.py`](../chart_processor/src/chart_processor/modules/schema_bridge/text_synthesizer.py)) | Compile `ChartData` + bounding box into `SegmentFigureRecord.searchable_text` | Normalizes nested chart semantics into one dense text string for downstream BM25 / vector search. |

---

## 3. Abstraction & Architecture

### 3.1 Information-Hiding Boundary (Filtered Out vs. Retained Across Module Boundaries)

To keep Phase 2/3 retrieval and backend orchestration insulated from computer-vision churn:

* **Filtered out inside `chart_processor`:**
  * Raw video byte streams, decoded frames skipped by the `160×90` scene gate, and temporary `640px` resized tensors.
  * Text-only lecture slides rejected by **Early Exit** (`has_figure = False` emits `[]` figures with zero extraction cost).
  * Moving presenter pixels filtered by [`FrameCurator`](../chart_processor/src/chart_processor/modules/frame_curator/selector.py).
  * `RapidOCR` dotted-line CJK noise artifacts (`"二"`, `"区"` stripped by `_is_noise_token`), PyTorch/ONNX model weights, and malformed VLM JSON markdown fences.
* **Retained & formalized across boundaries ([`schemas/`](../chart_processor/src/chart_processor/schemas/chart_data.py)):**
  * Typed detection metadata (`SlideLayoutResult`, `DetectionBox`, `[0.0, 1.0]` normalized `BoundingBox`, `FigureType`).
  * Temporal video intervals (`start_time`, `end_time`, `start_sec`, `end_sec`, `representative_frame`, `detector_confidence`, `bbox`).
  * Canonical extracted schema (`ChartData`: `title`, `axes.x_axis`, `axes.y_axis`, `data_series`, `visual_cues`, `semantic_summary`) compiled into `SegmentFigureRecord.searchable_text`.

### 3.2 Modular Package Architecture (Dependency Inversion & Swappable Engines)

```mermaid
flowchart LR
    subgraph Entry["Presentation & CLI Layer"]
        CLI["chart-processor CLI (Typer)\ncli.py (process command)"]
        CFG["PipelineSettings (Pydantic + YAML)\nconfig/default.yaml & settings.py"]
    end

    subgraph Orch["Application Orchestration Layer"]
        PIPE["ChartProcessingPipeline\nprocess_image_file() | process_video_file()"]
        VID["Video Ingestor & Scene Gate\nvideo/ingestor.py"]
    end

    subgraph Core["Canonical Domain Contracts (schemas/)"]
        SCH["BoundingBox / SlideLayoutResult\nChartData / SegmentFigureRecord"]
    end

    subgraph Abstr["Abstract Module Contracts & Swappable Backends"]
        CUR["BaseFrameCurator -> FrameCurator\n(YOLOPersonDetector / temporal_median)"]
        DET["BaseDetector -> create_detector()\ntwo-stage | doclaynet | pp-doclayout | yolo"]
        EXT["BaseExtractor -> create_extractor()\nnative-ocr | winocr | onnxtr | qwen2-vl | smol-vlm | deplot"]
        VER["Optional Verifier & Debug\nSigLIP2SegmentVerifier | DebugReporter"]
        BRG["schema_bridge\nbuild_segment_figure_record() + ChartEmbedder"]
    end

    CLI --> CFG
    CFG --> PIPE
    CLI --> PIPE
    PIPE --> VID
    PIPE --> CUR
    PIPE --> DET
    PIPE --> EXT
    PIPE --> VER
    PIPE --> BRG
    PIPE --> SCH
    BRG --> SCH
```

**Shared Weight Optimization (`_sync_shared_clip`):** In [`pipeline.py` L117–L123](../chart_processor/src/chart_processor/pipeline.py#L117-L123), `ChartProcessingPipeline` passes Stage 2's already-loaded `TinyCLIP-ViT-40M` encoder directly into `NativeOCRExtractor.analyzer` via `share_clip_components(...)`, classifying `7` chart subtypes in Module 3 with zero duplicate model RAM.

### 3.3 Exact Codebase Mapping & Output Schema Contracts

| Architectural Layer | Module / File (`Chart/Graph-Processor`) | Swappable Strategies / Config Keys | Emitted Artifact |
| :--- | :--- | :--- | :--- |
| **CLI & Config** | [`cli.py`](../chart_processor/src/chart_processor/cli.py), [`settings.py`](../chart_processor/src/chart_processor/config/settings.py), [`default.yaml`](../chart_processor/config/default.yaml) | `--device`, `--detector-model`, `--extractor-model`, `--interval`, `--extract` | Rich terminal summary table |
| **Video Ingestion** | [`modules/video/ingestor.py`](../chart_processor/src/chart_processor/modules/video/ingestor.py) | `sample_interval_sec=2.0`, `scene_diff_mad=0.008`, `scene_diff_pixels=0.015` | Sampled `(frame_num, ts_sec, bgr)` stream |
| **Detection Factory** | [`modules/detector/__init__.py`](../chart_processor/src/chart_processor/modules/detector/__init__.py) | **`two-stage`** (default), `doclaynet`, `pp-doclayout`, `yolo` | `SlideLayoutResult` |
| **Extractor Factory** | [`modules/extractor/engines/__init__.py`](../chart_processor/src/chart_processor/modules/extractor/engines/__init__.py) | **`native-ocr`** (default), `winocr`, `onnxtr`, `qwen2-vl`, `smol-vlm`, `deplot` | `ChartData` + `NativeExtractionResult` |
| **Native CPU Analyzer** | [`modules/native_extractor/analyzer.py`](../chart_processor/src/chart_processor/modules/native_extractor/analyzer.py) | `cv_geometry.py` + `ocr_backends.py` + `subtype_classifier.py` | Axes, numeric ticks, rotated-Y labels, colors, shapes |
| **Debug Observability** | [`debug/reporter.py`](../chart_processor/src/chart_processor/debug/reporter.py) | `--debug / --no-debug` (`paths.debug: false` default) | `yes/`, `no/`, collages, `yes.md` / `no.md` |

Canonical output written per video to `<output_dir>/<video_stem>/segments.json` ([`pipeline.py` L457–L498](../chart_processor/src/chart_processor/pipeline.py#L457-L498)):
```json
{
  "video": "ROC_and_AUC_Clearly_Explained.mp4",
  "device": "cpu",
  "strategy": "two-stage",
  "extractor_model": "native-ocr",
  "sampled_frames": 488,
  "unique_frames_evaluated": 175,
  "cached_frames": 313,
  "cache_hit_pct": 64.14,
  "verified_segments_count": 24,
  "effective_stream_fps": 6.87,
  "segments": [
    {
      "start_time": "00:00:48.000",
      "end_time": "00:01:12.000",
      "start_sec": 48.0,
      "end_sec": 72.0,
      "representative_frame": "frame_001440.jpg",
      "frame_count": 13,
      "detector_confidence": 1.0,
      "bbox": [0.08, 0.14, 0.92, 0.89],
      "figure": {
        "figure_id": "ROC_and_AUC_Clearly_Explained_seg_001",
        "figure_type": "scatter_plot",
        "title": "Let'sstartwithsomedata..",
        "searchable_text": "Let'sstartwithsomedata.. Figure type: scatter_plot. ..."
      }
    }
  ]
}
```
*(In `--extract` off mode, each element inside `segments` keeps its timestamp bounds, `representative_frame`, `detector_confidence`, and `bbox`, omitting the nested `figure` extraction block.)*

---

## 4. Pattern Recognition (Core Domain Patterns + Development Report Receipts)

### 4.1 Four Core Domain & Runtime Patterns (Plain Language)

1. **People forgive 2–3 stray timestamps instantly, not waiting an extra minute → Runtime-First Bias**  
   When reviewing a lecture summarizer, users usually do not even notice if you include `2` or `3` wrong chart timestamps—they glance at the entry, skip it, and move on. Making that user sit through an extra minute (or ten minutes) just for charts to process breaks the experience immediately. This drove a deliberate **runtime-first development bias**: whenever a trade-off appeared between slightly cleaner predictions and dramatically faster execution, we prioritized speed first and kept heavier double-checking disabled by default.
2. **Real student laptops share resources, and most of a lecture isn't even charts**  
   Week 04 survey picks assumed cropped standalone charts running on roomy workstation graphics hardware. In real deployment, a student laptop shares limited resources with video decoding and speech transcription—and often runs purely on processor power without graphics acceleration—while roughly **7 out of 10 moments** across a typical lecture contain no chart at all. That forced us to replace giant vision-language models up front with a fast empty-slide check that skips plain text and talking-head moments right away.
3. **Charts usually stay still while the speaker talks, so read them once instead of over and over**  
   Once an instructor displays a plot, it **usually** sits in roughly the same spot on screen for `10` to `60` seconds while they explain what it shows. Re-reading the exact same text and axes every two seconds wastes most of your effort repeating identical work. Splitting fast video scanning (skipping unchanged moments) from slow text reading **once per distinct chart appearance** eliminated redundant OCR passes—and the lone outlier that broke this *"usually static"* behavior (`Veritasium`'s panning chaos lecture) immediately slowed down, confirming why static holds created our speedup.
4. **Animation videos are much harder because weird visual objects keep popping up like fake charts**  
   Normal classroom slide decks are predictable—text bullets, clean boxes, or a speaker at a desk. In **animated math and science lectures** (`IMO`, `Matrices`, `Number Cross`), high-contrast visual shapes continually glide onto screen—3D cubes, puzzle grids, moving vector arrows, parallelograms—drawn in the exact same style as real plots. Rather than returning to painfully slow document transformers to inspect those animations, we taught our lightweight second check to recognize puzzle grids, formulas, and arrow diagrams explicitly so animated lookalikes get filtered cleanly with almost zero extra wait.

### 4.2 Appended Quantitative Receipts from [`docs/chart_development_report.md`](./chart_development_report.md)

The experimental progression across Phases 1–5 validates those four patterns quantitatively and adds concrete empirical guardrails:

* **Receipt A — Hardware & Latency Reality (Phases 1 → 2 → 3A → 4A):**  
  `ChartGemma (3B)` (`7.90/10` Week 04 score) was incompatible with the target `4 GB` RTX 2050 laptop (`2,867 MB` 70% cap beside Windows DWM + Whisper) and CPU-only (`i5-13420H`) execution. On CPU, `YOLOv8n-DocLayNet` hit **`11.9–23.4 FPS`**, whereas `PP-DocLayoutV3` ran at **`~1.25 FPS`** (cancelled `>10 min` at `1,647/2,297` `Riemann` frames), `google/deplot` hung **`>180 s`** (`4` frames), and `SmolVLM-256M` took **`26.91 s/fr`** while mislabeling math grids (`2/5`). Keeping `verify_segments: false` (`SigLIP-2` `297–416 ms/seg` optional) yielded **`5.73–8.59 FPS` end-to-end CPU** on `4/5` full lectures (`154.26 min` finished in `11.9 min`) and **`2.74%` combined FP (`97 / 3,541` non-chart frames)** across all `8` Phase 5 videos (`0.00%` FP on `StatQuest` & `Primer`, `2.15%` `Veritasium`, `1.93%` `Riemann`, `4.22%` `IMO`, `3.31%` across `3` short clips; loose segment bboxes tolerated for navigation).
* **Receipt B — Temporal Deduplication & Animation Prompt Tuning (Phases 3B–3C → 5A):**  
  Across `4,627` sampled frames (`5` full lectures), `71.2%` (`3,294`) contained no charts, and the `160×90` scene gate skipped **`47.46%` (`2,196` frames)** (`69.63%` on `Riemann`, `64.14%` on `StatQuest`), amortizing `RapidOCR` to **`106` calls**. Meanwhile, `Veritasium Logistic Map` dropped to `11.63%` cache hits during camera pans and `3,768.1 ms/seg` on dense scanned papers (**`4.22 FPS`**). On animated STEM clutter, cascading `DocLayNet` into zero-shot `TinyCLIP` cut `Numberphile` FPs from **`60.77%` (`coco`) → `5.26%` (`doclaynet`) → `0.13%` (`1/741`)**, and `v1 → v3` contrastive prompts cut `Number Cross 4` **`-91.6%` (`119→10`)**, `IMO` **`-76.8%` (`1,015→235`)**, and `Matrices` **`-42.4%` (`229→132`)** at `0 ms` runtime penalty.
* **Receipt C — Aesthetic Overfitting Warning (Phase 3D Negative Result):**  
  Fine-tuning a supervised head (`tinyclip_chart_head.pt`) on `4,425` frames across `5` math videos produced **`99.8%` in-sample recall** (`100.0%` 2-layer MLP) because 100% of training positives had dark backgrounds. On Leave-One-Video-Out validation, recall collapsed to **`33.0%` (`IMO`)** and **`55.2%` (`Riemann`)**, and white classroom fixture `Test_Sample/image_b973d7c2.jpg` failed at **`0.265` (< `0.50`)** while pure **zero-shot `TinyCLIP` passed at `0.895`**. We reverted to pure zero-shot `TinyCLIP`, which later handled unseen white `StatQuest` slides (`conf = 1.00`) and `Python_in_100_Seconds` web plots (`3/3`).
* **Receipt D — Native OCR Precision & Zero-Cost Residual Filter (Phases 4B & 5B):**  
  Running once per merged segment justified **`RapidOCR (PP-OCRv4)` (`1,358.1 ms`, `13.7` tokens incl. `N=k2`, `nπ(x)`, rotated `ERG (μV)`)** over `winocr` (`17.3 ms`, `6.9` tok, drops math & rot-Y) and `OnnxTR` (`848.2 ms`, mangled math). Crucially, inspecting residual unseen false positives (`There_is_no_Fourth_dimension` `2/61` had `0` ticks & `plot_box=None`; `This_is_MIT` `1/52` CAD wireframe had `0` OCR tokens; `Veritasium` fractal `conf=0.52` had `0` ticks) shows a **`0 ms` post-OCR structural gate** can halve remaining Phase 5B FPs (`3.31% → 1.66%`).

---

## 5. The Design: CLI Architecture & Backend Handover

### 5.1 Entrypoint Architecture & Configuration Layering (`chart-processor` Typer CLI)

Defined in [`pyproject.toml`](../chart_processor/pyproject.toml#L45-L46) as `chart-processor = "chart_processor.cli:app"`, [`cli.py`](../chart_processor/src/chart_processor/cli.py) exposes a single-command Typer CLI (`process` bound directly at root: `chart-processor -i <path> [OPTIONS]`).

Design flow inside [`cli.py`](../chart_processor/src/chart_processor/cli.py#L116-L207):
1. **YAML-First + Flag Override Resolution:** Loads baseline defaults via `PipelineSettings.load_from_yaml()` from [`chart_processor/config/default.yaml`](../chart_processor/config/default.yaml), then applies explicit CLI option overrides cleanly before instantiating `ChartProcessingPipeline`.
2. **Working-Directory Isolation:** Relative `--output` and `--debug-dir` paths resolve against `PACKAGE_ROOT` (`chart_processor/`) via [`PathsConfig.get_resolved_output_dir()`](../chart_processor/src/chart_processor/config/settings.py#L56-L72) so running the CLI from any directory never scatters stray `output/` folders.
3. **Media-Type Dispatch by File Extension:**
   * Images (`.png`, `.jpg`, `.jpeg`, `.webp`) → `pipeline.process_image_file()` → emits `chart_data.json` + Rich summary table (or prints `"Early Exit / Filtered (0 output)"`).
   * Videos (`.mp4`, `.mkv`, `.avi`, `.mov`, `.webm`) → `pipeline.process_video_file()` → streams through FFmpeg + scene gate + segment merge → emits `<output_dir>/<video_stem>/segments.json` + Rich multi-stage benchmark table (Stage 1 YOLO, Stage 2 TinyCLIP, optional Verifier, optional Extractor, YES/NO count, Wall/CPU FPS).
   * Unsupported extensions → prints error in Rich console and exits with `typer.Exit(code=1)`.

### 5.2 Complete CLI Option & Default Matrix

| Group | Flag (Short) | Type / Choices | Default (`cli.py` / `default.yaml`) | Behavior & Contract |
| :--- | :--- | :--- | :--- | :--- |
| **I/O** | `--input`, `-i` | `Path` (`exists=True`) | *Required* | Slide image or lecture video path. |
| **I/O** | `--output`, `-o` | `Optional[Path]` | `chart_processor/output` | Output directory for `chart_data.json` or `<stem>/segments.json`. |
| **Hardware** | `--device` | `cpu \| cuda \| auto` | **`cpu`** | CPU-first project default (`cuda` enforces `--gpu-cap`; falls back to `cpu` if CUDA torch absent). |
| **Hardware** | `--gpu-cap` | `float` (`0.10..0.95`) | **`0.70`** | Hard PyTorch VRAM fraction cap when `device=cuda`. |
| **Models** | `--detector-model` | `two-stage \| pp-doclayout \| doclaynet \| yolo` | **`two-stage`** | Stage 1 proposal + Stage 2 zero-shot `TinyCLIP` filter. |
| **Models** | `--extractor-model` | `native-ocr \| winocr \| onnxtr \| smol-vlm \| deplot \| qwen2-vl` | **`native-ocr`** | Structured chart extractor (`PP-OCRv4 RapidOCR + OpenCV + shared TinyCLIP`). |
| **Models** | `--verify-segments / --no-verify-segments` | `bool` | **`False`** (`--no-verify-segments`) | Optional `SigLIP-2 Base` binary crop verifier (disabled by default). |
| **Video** | `--interval`, `-t` | `float` (`> 0`) | **`2.0`** | FFmpeg uniform sampling period in seconds (`0.5 FPS`). |
| **Video** | `--scene-gate / --no-scene-gate` | `bool` | **`True`** (`--scene-gate`) | `160×90` diff gate (`MAD < 0.008`, `diff_pixels < 0.015`) copying cached layout results. |
| **Video** | `--extract / --no-extract` | `bool` | **`False`** (`--no-extract`) | Keeps default video scan timestamp-only (`O(frames)` detector); pass `--extract` to run Module 3 (`native-ocr` by default) once per segment. |
| **Curation** | `--curator-method` | `auto \| temporal-median \| occlusion-score \| last-frame` | **`auto`** | Strategy for resolving presenter occlusion in multi-frame slide batches. |
| **Resolution** | `--detection-max-size`, `--extraction-max-pixels` | `int`, `int` | `640`, `589824` | Two-tier CPU resize: `<=640px` detection, `<=589,824 px` (`768×768`) crop budget. |
| **Artifacts** | `--save-crops / --no-save-crops` | `bool` | `False` (`CLI`) / `True` (`YAML`) | CLI disables crop dumps by default unless `--save-crops` or `--debug` is passed; `default.yaml` keeps `true` for programmatic callers. |
| **Debug** | `--debug / --no-debug`, `--debug-dir` | `bool`, `Optional[Path]` | `False`, `<output>/debug` | Opt-in visual forensics (`yes/`, `no/`, collages, `yes.md`, `no.md`, `segments_debug.json`). |
| **Logging** | `--log-level` | `DEBUG \| INFO \| WARNING \| ERROR` | **`INFO`** | Python root logger verbosity. |

### 5.3 Standard Operational CLI Recipes

```powershell
# 1. Production Lecture Video Scan + Native CPU Extraction (Two-Stage + RapidOCR, Clean JSON Only)
chart-processor -i lecture.mp4 --extract

# 2. Fast Timestamp-Only Scan on CPU (outputs segments.json with bboxes & timestamps, no OCR)
chart-processor -i lecture.mp4

# 3. Single Classroom Slide Processing (Early Exit on text slides, full schema on charts)
chart-processor -i Test_Sample/image_b973d7c2.jpg -o ./out

# 4. Forensic Audit Mode (writes yes/no frames, collages, cropped figures & markdown reports)
chart-processor -i lecture.mp4 --extract --debug --save-crops -o ./output/debug_audit

# 5. Fast Windows-Native OCR Override or Explicit 4 GB GPU VLM Mode
chart-processor -i lecture.mp4 --extract --extractor-model winocr
chart-processor -i slide.jpg --device cuda --gpu-cap 0.70 --extractor-model qwen2-vl
```

### 5.4 `backend` (`main` @ `ae79129`) Convergence Checklist

Since `origin/final-report` merged, `main` (`ae79129`, PR #12) upgraded slide segmentation and OCR (`FastVisualSegmenter` with `320×180` 1-pass `4×4` grid MAD + `PP-StructureV3` `PP-OCRv6_tiny` at 720p), while `backend/app/pipeline/ingestion/chart_figures.py` still runs Phase 2's v1 bridge. To converge the verified CPU-first v2 stack from `Chart/Graph-Processor` into `main`:

| Target Component (`main` @ `ae79129`) | Current State Observed on `main` | Required Handover Update |
| :--- | :--- | :--- |
| **`backend/app/pipeline/ingestion/chart_figures.py`** (`L60`, `L115–L288`) | Imports `YOLOLayoutDetector` + `yolov8n_doclaynet.pt` directly; `EXTRACTORS = ("none", "qwen2-vl", "smol-vlm", "deplot")` with `CHART_EXTRACTOR_MODEL="none"` default; no `TinyCLIP` sharing | Switch detector call to `create_detector("two-stage")` (configurable via `CHART_DETECTOR_MODEL`), extend `EXTRACTORS` + default fallback to `"native-ocr"` (`NativeOCRExtractor`), and call `share_clip_components(...)` per [`pipeline.py` L117–L123](../chart_processor/src/chart_processor/pipeline.py#L117-L123). |
| **Keyframes vs. Raw Video Stream Integration** | `main` runs `FastVisualSegmenter` (`segmenter.py`, `SEGMENTER_BACKEND=fast`) and passes each slide keyframe into `ChartProcessorFigureDetector` via `orchestrator.py` | Keep per-keyframe hook for slide lectures; expose `iter_sampled_video_frames` + `TwoStageChartDetector` temporal segmenting as an optional path for continuous math/animation videos where slide-cut segmenters under-segment continuous plots. |
| **Post-OCR Residual Gate** ([`analyzer.py` L94–L110](../chart_processor/src/chart_processor/modules/native_extractor/analyzer.py#L94-L110), [`pipeline.py` L313–L323](../chart_processor/src/chart_processor/pipeline.py#L313-L323)) | `_assess_chart_likelihood` does not reject `scatter_plot` / low-conf crops lacking both numeric ticks and OCR tokens | Check `res.is_likely_chart` plus a `0`-numeric-tick **and** `0`-valid-OCR-token guard before accepting extracted figures into `FigureRecord` (`3.31% → 1.66%` projected FP reduction at `0 ms`). |
| **Automated Verification Suite** | [`chart_processor/tests/`](../chart_processor/tests/integration/test_full_pipeline.py) passes **`42 / 42` tests (`50.39 s`)**; `main` has `backend/tests/unit/test_chart_processor_figures.py` | Preserve `test_chart_processor_figures.py` invariants (`merge_figures`, `figure_search_text`, no placeholder text indexed) while porting native OCR, debug reporter, and scene-gate tests into backend CI before merging. |

---

*AI Assistance Declaration (per `AGENT.md` Section 2.1):*  
`– Antigravity. Gemini 4, Google, Antigravity IDE, accessed December 2, 2026.`  
*(Prompts: synthesizing Chart/Graph processor development findings, CLI & architecture contracts, and refined Computational Thinking handover pillars into `docs/chart_handover.md`.)*
