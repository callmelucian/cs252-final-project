# ASR Module Handover Report: Decomposition, Architecture, Pattern Recognition & CLI Design

> **Course:** CS252 – Computational Thinking (AY 2026–2027)  
> **Project:** Prompt-Guided Navigation in Lecture Videos (Group 05)  
> **Branch:** `Chart/Graph-Processor` (handover toward `main` at `ae79129`)  
> **Component:** Module 2 — Automatic Speech Recognition (`lecture_stt` on `Reasearh_on_ASR` → `asr_benchmark` S4-base on this branch → `backend` ingestion on `main`)  
> **Empirical Evidence Companion:** [`docs/asr_development_report.md`](./asr_development_report.md) · [`asr_benchmark/asr_pipeline.py`](../asr_benchmark/asr_pipeline.py) · [`asr_benchmark/run_s4_10video_eval.py`](../asr_benchmark/run_s4_10video_eval.py)

---

## Executive Summary

Across Weeks 04–12, the ASR module evolved from a GPU-first standalone package (`lecture_stt` on branch `Reasearh_on_ASR`, defaulting to multilingual `large-v3-turbo`) into a CPU-feasible, slide-context-assisted **`S4-base`** architecture (`faster-whisper base.en CPU int8` + `480p PP-OCRv6_small` post-ASR correction), validated across **Earnings-21 (10.75h GPU)**, **ACL-6060 & TED-LIUM (50 CPU clips)**, **SlideASR-Bench (10 clips)**, **10 real YouTube lectures (50.72m)**, and **40 MIT OpenCourseWare lectures (202.29m)** *(raw OCW clips/JSON archived off-repo; full metrics and milestone checkpoints in [`docs/asr_development_report.md`](./asr_development_report.md) §4.5)*.

This handover translates those research results into the four Computational Thinking pillars needed for Phase 2 (Visual/Chart), Phase 3 (Synchronization & Indexing), and `backend/` production integration on `main`:
1. **Decomposition:** Reordering ingestion from *speech-first* to *cheap-slide-first* on CPU while keeping clean single-purpose stages.
2. **Abstraction & Architecture:** Bridging `lecture_stt` (`Reasearh_on_ASR`), [`asr_benchmark`](../asr_benchmark/asr_pipeline.py) (runnable on this branch), and `backend/app/pipeline/` (`main` at `ae79129`) through non-destructive JSON contracts.
3. **Pattern Recognition:** Carrying forward Week 07's core insights (`Patterns 1–3`) **appended with empirical findings from Phases 1–4C (`Patterns 4–7`)**.
4. **CLI & Integration Design:** Distinguishing what is **runnable today on `Chart/Graph-Processor`** (`asr_benchmark/` + `unittest`) from the **target `lecture-stt` v2 CLI specification** and the **`main` backend convergence checklist** (`distil-small.en` vs. `base.en` + confidence-gated `search_aliases`).

---

## 1. Decomposition

### 1.1 Dual-Scale Stage Decomposition (Speech Sub-Pipeline + Multimodal CPU Ordering)

In `docs/Week05/report.md` (`Reasearh_on_ASR`), pure speech processing (`lecture_stt`) was decomposed into **6 sequential stages** (`Tasks 1.1–1.6`). However, Phases 3–4 proved that without a GPU, running heavy acoustic transcription *before* visual slide analysis leaves ASR blind to domain jargon and bottlenecks CPU threads. We therefore compose the Week 05 speech pipeline inside a **two-path CPU-friendly ingestion decomposition**:

```text
[Lecture Media (.mp4/.mkv/.wav)]
  ├── Stage 1: Container & Abuse Validation     (MediaValidator: size, duration, stream check)
  │
  ├── Path A — Cheap Slide Glossary Pre-Pass (runs BEFORE or alongside ASR on CPU)
  │     ├── Stage A1: 480p Scene Cut & Keyframe Extract   (PySceneDetect threshold=8.0)
  │     ├── Stage A2: Perceptual Dedup & Motion Settling  (dHash64 Hamming <= 4 reuse; chalkboard gate)
  │     └── Stage A3: Lightweight OCR Vocabulary Pre-Pass (PP-OCRv6_small fast_text -> slide_vocab)
  │
  └── Path B — Stripped-Down Acoustic Pipeline (6-Stage Core preserved)
        ├── Stage B1 (Task 1.3): Audio Conditioning       (FFmpeg 16kHz mono s16le PCM / native WAV bypass)
        ├── Stage B2 (Task 1.4): Silence Filtering        (Silero VAD vad_filter=True)
        ├── Stage B3 (Task 1.5): Word-Level EN ASR        (faster-whisper base.en, int8, beam=1, -l en)
        └── Stage B4 (Task 1.6): Non-Destructive Patching (PhoneticOCRCorrector, prob < 0.80 -> aliases)
```

### 1.2 Why Each Sub-Task Exists (Proven Failure Modes Prevented)

| Sub-Task | Responsibility | Failure Mode Caught in Experiments |
| :--- | :--- | :--- |
| **1.1 Validation** | Format probe, corrupt-stream rejection, duration/size bounds | Prevents DoS/format crashes before loading CTranslate2 weights. |
| **A1–A2 Visual Dedup** | 480p downscale + `dHash64` reuse (`OCR_REUSE_MAX_HAMMING = 4`) | Skips repeated slide OCR; prevents `3.6×` cut explosion on chalkboard talks without gating. |
| **A3 `fast_text` OCR** | `PP-OCRv6_small` (`1.78s/slide`, `1,224 MB` RAM) | Avoids `PP-StructureV3`'s `4.97s/slide` / `2,981 MB` RAM overhead when extracting glossary words. |
| **B1 16kHz Conditioning** | Normalize `.mp4/.mkv/.mp3/.wav` into 16kHz mono PCM | Eliminates container/sample-rate drift; bypasses FFmpeg when input is already 16kHz mono WAV. |
| **B2 Silero VAD** | Strip non-speech gaps before Whisper decoding | Cut Earnings-21 `4330115` WER from `16.96%` (`--no-vad`) down to `15.63%`. |
| **B3 `base.en` CPU ASR** | `int8`, `beam_size=1`, `-l en`, `word_timestamps=True`, **no `hotwords`** | Eliminates `hotwords` `2.3×` CPU slowdown (`23.5s → 53.3s`) and `tiny.en`'s `19.5%` math collapses. |
| **B4 Gated Lexical Structuring** | Align tokens to `[slide_start, slide_end]` + `prob < 0.80` phonetic match | Fixes Task 1.6 (no-op in `lecture_stt` v1) while blocking `76.0%` high-prob false overwrites. |

---

## 2. Abstraction & System Architecture

### 2.1 Information Hiding Boundary: Filter Out vs. Retain

To decouple acoustic math from Phase 2 (Visual/Chart) and Phase 3 (Synchronization & Search):
* **Filtered out inside the ASR boundary:** Raw video frame buffers during audio decode, FFmpeg demux byte streams, room noise/silence gaps stripped by Silero VAD, CTranslate2 INT8 quantization states, and raw OCR character bounding boxes (`SlideOCRResult` noise such as `"eD-e"`).
* **Retained & formalized across module boundaries:** Typed Pydantic / dataclass word timelines (`TimedWordRecord` / `WordToken`), raw verbatim transcripts (`full_transcript`), confidence scores (`probability`), keyframe hashes (`dHash64`), and additive OCR search aliases (`search_aliases` / `PatchRecord`).

### 2.2 Three-Repo Layer Mapping (Standalone `lecture_stt` → `asr_benchmark` → `backend`)

```mermaid
flowchart LR
    subgraph CLI_API["Presentation / Trigger Layer"]
        C1["lecture-stt CLI (v2 S4-base)\nlecture_stt/cli.py"]
        B1["FastAPI Upload / Effort API\nThreadBudget (ASR_SHARE=0.4)"]
    end

    subgraph ORCH["Application / Orchestration Layer"]
        STTP["STTPipeline\nValidate -> Extract -> VAD -> ASR -> Patch"]
        BE_ORCH["PipelineOrchestrator (backend)\nSegmenter -> fast_text OCR || ASR -> Sync -> Embed/BM25"]
    end

    subgraph CORE["Domain Contracts (Zero Framework Lock-In)"]
        ENT["WordToken / TimedWordRecord\nSpeechSegment / ASRResultRecord\nSegmentRecord (dHash64)"]
    end

    subgraph INFRA["Infrastructure & Swappable Engines (DIP)"]
        FW["FasterWhisperEngine / CPUWhisperRunner\n(base.en int8 beam=1 -l en)"]
        OCR["CallmelucianOCRHelper\n(480p PP-OCRv6_small fast_text)"]
        PATCH["PhoneticOCRCorrector\n(prob < 0.80 -> search_aliases)"]
        MOCK["MockASREngine / DefaultASREngine"]
        EXP["JsonExporter / SrtExporter / TxtExporter"]
    end

    C1 --> STTP
    B1 --> BE_ORCH
    STTP --> ENT
    BE_ORCH --> ENT
    STTP --> INFRA
    BE_ORCH --> INFRA
```

| Layer | `lecture_stt` (`Reasearh_on_ASR`) | `asr_benchmark/` (`Chart/Graph-Processor`) | `backend` (`main` @ `ae79129`) |
| :--- | :--- | :--- | :--- |
| **Interface / CLI** | `lecture_stt/cli.py` (`build_parser`) | [`run_benchmark.py`](../asr_benchmark/run_benchmark.py), [`run_s4_10video_eval.py`](../asr_benchmark/run_s4_10video_eval.py) | HTTP job router + `EffortLevel` (`hardware.py`) |
| **Orchestrator** | `STTPipeline` (`pipeline/orchestrator.py`) | `run_phase_b_ocr()` → `run_phase_c_s4()` | `PipelineOrchestrator` (`orchestrator.py`) |
| **ASR Engine** | `FasterWhisperEngine` (`engines/faster_whisper.py`) | [`CPUWhisperRunner`](../asr_benchmark/asr_pipeline.py#L309-L379) | `FasterWhisperASREngine` (`ingestion/asr.py`: `distil-small.en` for EN, `condition_on_previous_text=False`) |
| **OCR & Sync** | *Not implemented* (Task 1.6 is a no-op strip) | [`CallmelucianOCRHelper`](../asr_benchmark/ocr_helper.py) + [`PhoneticOCRCorrector`](../asr_benchmark/asr_pipeline.py#L171-L306) | `FastVisualSegmenter` (`segmenter.py`) + `PPStructureV3OCREngine` (`PP-OCRv6_tiny` 720p, `ocr.py`) + `segment_words()` + `build_segment_index_text()` |
| **Schema Contract** | `SpeechSegment`, `WordToken`, `ValidationReport` | `WordItem`, `PatchRecord`, `VideoSlideSegment` | `SegmentRecord`, `TimedWordRecord`, `ASRResultRecord` |

### 2.3 Canonical Schema Extension (Preserving `v1.0` Compatibility)

Downstream indexing (`orchestrator.py`'s `build_segment_index_text`) **must consume structured JSON (`ASRResultRecord` / `SpeechSegment`), never `.srt` or `.txt`**, because flat subtitles discard per-word confidence (`WordToken.probability` / `TimedWordRecord.confidence`) required for safe gating.

To integrate `S4-base` without breaking existing consumers, extend `ASRResultRecord` / `speech_segments.json` **additively** (`version: "1.1"`):
```json
{
  "version": "1.1",
  "model": "base.en",
  "ocr_assist": "fast_text",
  "patch_policy": { "max_word_prob": 0.80, "mode": "aliases_only" },
  "segments": [
    {
      "id": 1,
      "slide_index": 3,
      "start_time": 124.20,
      "end_time": 131.80,
      "text": "If it is not in the list, I am going to return faults.",
      "search_aliases": [
        { "raw": "faults", "alias": "False", "prob": 0.160, "phonetic_score": 72.7, "source_slide": 3 }
      ],
      "words": [
        { "word": "faults.", "start": 131.12, "end": 131.75, "probability": 0.160 }
      ]
    }
  ]
}
```
And in `backend/app/pipeline/orchestrator.py`, append validated `search_aliases` inside `build_segment_index_text(ocr_text, formula_text, figure_text, asr_text + " " + alias_text)` so BM25 / embeddings match `"False"` or `"CS131"` while user-facing captions keep clean spoken English.

---

## 3. Pattern Recognition (Baseline + Appended Research Findings)

Combining Week 07's structural observations (`Patterns 1–3`) with the empirical discoveries from [`docs/asr_development_report.md`](./asr_development_report.md) (`Phases 1–4C`, covering `Reasearh_on_ASR` GPU trials and 60 CPU slide/lecture runs across `SlideASR-Bench`, `10` YT videos, and `40` MIT OCW videos) yields **seven actionable patterns**:

### Baseline Patterns (Week 07 Handover)

* **Pattern 1 — "If the class is strictly in English, stop making the model guess 99 languages." (`EN Specialization > Parameter Count`)**
  * *Proof:* On RTX 2050 (Phase 2B, `3.19h` Earnings-21), `base.en` (`74M`, `18.36%` WER, `58.24s`, `2,547.5 MiB`) beat multilingual `small` (`244M`, `18.86%` WER, `113.87s`, `3,539.5 MiB`) at **~2× speed and -1 GB VRAM**. On CPU (`acl6060`), `base.en` cut WER by `4.69 pp` vs. `tiny.en`; across all **50 lectures (`253.01 min`)**, `base.en` beat `tiny.en` **37/50 times** (`6.45%` vs. `7.39%` raw WER) and avoided `tiny.en` math collapses (`19.49%` vs. `9.42%` on `Numberphile_Riemann_paper`).
* **Pattern 2 — "A GPU is a 32-lane highway; a CPU is a 1-lane alley." (`Stop Calling Heavy Work Inside the Audio Loop`)**
  * *Proof:* Removing GPU batching (`batch=32 → 1`) turned flat GPU scaling into $O(T_{\text{audio}})$ linear CPU scaling (**`12.57×` slower pure inference** at 60m, making pure-audio `small` infeasible under `ASR_SHARE=0.4`). Worse, feeding OCR `hotwords` into Whisper's CPU decoder (`S3`/`S5`) **doubled runtime (`23.53s → 53.34s`, `14.3 min`/hr)**, whereas moving OCR matching **post-ASR (`S4`)** took only **`0.026s–0.321s` total**.
* **Pattern 3 — "Speech is way easier to understand when you can literally read the slide behind the professor." (`OCR → ASR`)**
  * *Proof:* Running lightweight **480p `PP-OCRv6_small` (`fast_text`)** (`1.78s/slide`, `2.8×` faster and `2.4×` less RAM than `PP-StructureV3`) provides the lecture's exact domain spellings (`CS131`, `AlexNet`, `Savarese`, `False`), jumping **`SlideASR-Bench` entity recall `+14.50 pp`** (`33.33% → 47.83%`) and **`CS231n_L1` recall `+20.0 pp`** (`76.67% → 96.67%`).

### Appended Patterns from ASR Research (`Phases 1–4C`)

* **Pattern 4 — "Deletions mean broken audio prep; Substitutions mean missing vocabulary." (`Asymmetric Error Signature`)** *(Appended from Phase 2B & Phase 4A–4C)*
  * *Proof:* On un-tuned Earnings-21 (Phase 2B), **Deletions (`10.23%–12.48%`)** exceeded Substitutions (`4.62%–6.59%`). Once Silero VAD + `-l en` stabilized boundaries across our **50 lectures**, Deletions dropped to `1.92%` (`S4-base`), leaving **Substitutions as `47.4%` (`3.42%`) of all remaining errors** (`63%` on `SlideASR-Bench`). Once VAD/language are fixed, throwing larger acoustic models at jargon substitutions yields diminishing returns compared to slide vocabulary injection.
* **Pattern 5 — "Don't interrupt a confident speaker just because a slide has a similar-sounding word." (`Mandatory prob < 0.80 Gate & Non-Destructive Aliases`)** *(Appended from Phase 4B + Phase 4C `n=50`)*
  * *Proof:* [`PhoneticOCRCorrector`](../asr_benchmark/asr_pipeline.py#L179-L296) in the benchmark harness still defaults to `high_prob_cutoff=0.88` (`ratio >= 84.0`) for experiment comparability. Inspecting all **342 patches** made by `S4-base` across 50 transcripts showed **`76.0%` (`260/342`) overwrote high-confidence tokens (`prob ≥ 0.80`)** — turning `"course"` (`0.999`) → `"Courses"`, `"images"` (`0.993`) → `"Image"`, `"call"` (`0.996`) → `"callee"`, which raised WER on **42/50** clips (`6.45%` raw → `7.21%` patched). Meanwhile, the `24.0%` (`82/342`) low-confidence matches (`prob < 0.80`) caught genuine misses like `"faults"` (`prob=0.160`) → `"False"`. Production integration must enforce `prob < 0.80` and emit additive `search_aliases` instead of mutating transcripts.
* **Pattern 6 — "When a prof paces in front of a chalkboard, the slides aren't changing — the prof is just blocking the camera." (`Skip OCR Patching on Chalkboard / Motion Cuts`)** *(Appended from Phase 4B + Phase 4C `Phase B`)*
  * *Proof:* Across both lecture suites, **`no_slide` chalkboard talks triggered `3.6×` more `PySceneDetect` cuts** (`37.2` vs. `10.2` on YT10; `30.2` vs. `8.2` on OCW40) than typed slides — multiplying OCR time **`2.1×–4.85×`** (`10.79s` vs. `5.05s` OCW; `42.56s` vs. `8.77s` YT) and yielding messy chalk fragments (`"n-r"`, `"iullspace"`, `"DaSis"`) that produced `108` noise patches across the `25` `no_slide` videos. *(On `main`, `FastVisualSegmenter` adds a `4×4` spatial grid MAD filter to suppress small corner/presenter motion; lexical OCR patching should still be skipped on noisy/high-cut chalkboard segments.)*
* **Pattern 7 — "Nobody searches a lecture for `'Courses'` vs. `'course'` — they search for `'Karatsuba'` or `'False'`." (`Evaluate Retrieval & Term Recall, Not Raw WER Alone`)** *(Appended from Phase 4C → Phase 3 Transition)*
  * *Proof:* Unweighted WER penalizes cosmetic plural shifts equally with losing a core keyword. Moving forward into Phase 3 Search & Sync, ASR + OCR integration must be evaluated via **Technical Term Recall + Segment Navigation Recall@K / MRR** over `[slide_start, slide_end]` intervals.

---

## 4. Architecture & CLI Design (Runnable Tools + Target `lecture-stt` v2 + `main` Sync)

### 4.1 What Runs Today on This Branch vs. Target `lecture-stt` v2 Spec

> [!IMPORTANT]
> **Branch Reality Check for Teammates:**
> - **Runnable today on `Chart/Graph-Processor`:** [`asr_benchmark/`](../asr_benchmark/asr_pipeline.py) (`python -m unittest asr_benchmark.test_benchmark_helpers -v` → **8/8 passing**, plus [`run_benchmark.py`](../asr_benchmark/run_benchmark.py) and [`run_s4_10video_eval.py`](../asr_benchmark/run_s4_10video_eval.py)).
> - **Legacy `lecture-stt` v1 CLI:** Lives on branch `Reasearh_on_ASR` (`lecture_stt/src/lecture_stt/cli.py`), still defaulting to `--model large-v3-turbo`, `--language None`, `--beam-size 5`, and `--file`.
> - **Section 4.2 below is the target `lecture-stt` v2 CLI specification** if the standalone CLI package is upgraded to match `S4-base` + [`chart-processor`](../chart_processor/src/chart_processor/cli.py#L24-L115).

Comparing the Week 05 `lecture-stt` v1 CLI (`Reasearh_on_ASR:lecture_stt/src/lecture_stt/cli.py`), the CPU benchmark script [`run_s4_10video_eval.py`](../asr_benchmark/run_s4_10video_eval.py#L1040-L1052), and sibling module CLI conventions ([`chart_processor/cli.py`](../chart_processor/src/chart_processor/cli.py#L24-L115)) reveals four breaking gaps in `lecture-stt` v1:

| Design Parameter | Legacy `lecture-stt` v1 (`Reasearh_on_ASR`) | Target **`lecture-stt` v2 (`S4-base` Spec)** | Rationale from Phases 1–4C |
| :--- | :--- | :--- | :--- |
| **`--model` / `-m`** | `large-v3-turbo` (`800M`) | **`base.en`** (`74M`) | Beats `small` on accuracy/VRAM (`2×` fast GPU); avoids `tiny.en` collapses; CPU-feasible (`4.4–4.8m`/hr). |
| **`--language` / `-l`** | `None` (Auto-detect) | **`en`** | Project is EN-only; skips lang-id overhead & foreign hallucinations. |
| **`--device` / `--compute-type`** | `auto` / `default` | **`cpu` / `int8`** (`auto` optional) | Laptops/default Docker have no GPU (`Phase 3`); `--cpu-threads` respects shared budgets. |
| **`--beam-size`** | `5` | **`1`** | Greedy beam 1 is essential for CPU `batch=1` latency (`RTF ~0.060`). |
| **Slide OCR Assist Flags** | *None* | **`--ocr-assist fast-text`** + **`--patch-mode aliases`** + **`--patch-max-prob 0.80`** | Operationalizes `S4-base` cleanly without `hotwords` (`2.3×` slowdown) or high-prob overwrites (`76%` bug). |

```powershell
# Runnable today on Chart/Graph-Processor (verified 8/8 unit tests + S4-base evaluation harness):
python -m unittest asr_benchmark.test_benchmark_helpers -v
python -m asr_benchmark.run_s4_10video_eval --per-category 5 --strategies S4-base --cpu-threads 4
```

### 4.2 Target `lecture-stt` v2 CLI Specification

To upgrade the standalone `lecture_stt` package cleanly with [`chart_processor`](../chart_processor/src/chart_processor/cli.py) symmetry (`--input`/`-i` alias alongside legacy `--file`/`-f`, `--output`/`-o`, `--device`, `--gpu-cap`):

```powershell
lecture-stt -i <video_or_audio> [-o <output_dir>] [options]
```

#### Complete Flag & Option Matrix

| Group | Flag (Short) | Type / Choices | Default | Behavior & Contract |
| :--- | :--- | :--- | :--- | :--- |
| **I/O** | `--input`, `-i` *(alias `--file`, `-f`)* | `Path` (Required) | — | Input `.mp4`, `.mkv`, `.webm`, `.wav`, or `.mp3`. |
| **I/O** | `--output`, `-o` *(alias `--output-dir`)* | `Path` | `./output` | Directory for `.json` (`v1.1`), `.srt`, `.txt`, and debug patch logs. |
| **Model** | `--model`, `-m` | `tiny.en \| base.en \| small.en \| base \| small \| mock` | **`base.en`** | Whisper checkpoint (`mock` for zero-weight CI tests). |
| **Model** | `--language`, `-l` | `str \| auto` | **`en`** | Passed directly to `faster-whisper` (`auto` sets `language=None`). |
| **Hardware** | `--device` | `cpu \| cuda \| auto` | **`cpu`** | Project default is CPU `int8`; `cuda` selects `int8_float16`. |
| **Hardware** | `--compute-type` | `auto \| int8 \| int8_float16 \| float16` | **`auto`** | Resolves to `int8` on CPU, `int8_float16` on CUDA. |
| **Hardware** | `--cpu-threads` | `int >= 1` (or `0` = auto) | **`4`** | Bounds CTranslate2 & OCR thread pool (mirrors `ASR_SHARE=0.4` scaling). |
| **Hardware** | `--beam-size` | `1..10` | **`1`** | Decoding beam width (`1` on CPU; raise only on GPU). |
| **Hardware** | `--batch-size`, `--gpu-cap` | `int \| None`, `0.10..0.90` | `None`, `0.60` | GPU auto-tuning ceiling via `GPUManager` (`60%` leaves room for Chart/VLM). |
| **VAD** | `--vad / --no-vad`, `--vad-threshold` | Bool, `0.0..1.0` | `True`, `0.5` | Keeps Silero VAD enabled; prevents silence hallucination insertions. |
| **S4 OCR** | `--ocr-assist` | `fast-text \| none` | **`fast-text`** | Auto-disabled (`none`) on audio-only inputs (`.wav`, `.mp3`). |
| **S4 OCR** | `--ocr-max-height`, `--ocr-reuse-hamming` | `int`, `int` | `480`, `4` | 480p downscale height + `dHash64` reuse threshold (negative disables reuse). |
| **S4 OCR** | `--scene-threshold` | `float` | `8.0` | `PySceneDetect ContentDetector` threshold (matches `backend` segmenter). |
| **S4 OCR** | `--patch-mode` | **`aliases \| overwrite \| off`** | **`aliases`** | `aliases` keeps raw text intact & emits `search_aliases`; `overwrite` mutates text. |
| **S4 OCR** | `--patch-max-prob` | `0.0..1.0` | **`0.80`** | Hard confidence gate: words with `prob >= 0.80` are **never** patched. |
| **S4 OCR** | `--skip-chalkboard-patch / --no-skip-chalkboard-patch` | Bool | `True` | Skips lexical patching on high-cut/chalkboard intervals (`cuts > 20/5min` or sparse noisy OCR). |
| **Export** | `--formats`, `--strict`, `--log-level` | List, Bool, Level | `json srt txt`, `False`, `INFO` | `--strict` enforces lecture duration/stream/size safety gates; telemetry prints stage timings + RTF. |

#### Guardrail & Validation Rules in `cli.py`
1. **Mutual Sanity Checks:** Reject `--hotwords` (intentionally **not exposed** in production CLI; log warning and ignore if passed via legacy config on CPU due to `2.3×` slowdown).
2. **Audio-Only Grace:** If `--input` has no video stream (`.wav` / `.mp3`), silently fall back `--ocr-assist` to `none` with a clear `INFO` log instead of crashing in `PySceneDetect`.
3. **Deterministic Exit Codes:** `0` = success (exports written + summary printed with `ASR_s`, `OCR_s`, `RTF`, `patches_kept`); `2` = CLI / `MediaValidationError` (bad file or strict-mode violation); `3` = runtime/engine failure (`ASRInferenceError` / missing FFmpeg).

#### Standard Usage Recipes
```powershell
# 1. Default Production CPU Mode (S4-base: base.en + 480p fast_text + non-destructive prob<0.80 aliases)
lecture-stt -i lecture.mp4 -o ./output

# 2. Pure-Audio CPU Fallback (for podcasts / .wav audio / low-RAM minimal mode)
lecture-stt -i lecture.wav -o ./output --ocr-assist none

# 3. GPU Accelerated Mode (60% VRAM cap + batched CUDA)
lecture-stt -i lecture.mp4 -o ./output --device cuda --gpu-cap 0.60 --beam-size 5

# 4. Instant CI / Contract Test (zero weights)
lecture-stt -i sample.wav -o ./output -m mock --formats json
```

---

### 4.3 `backend` (`main` @ `ae79129`) Convergence Checklist

Since `origin/final-report` merged, `main` (`ae79129`, PR #12) already moved off `small` (`244M`) to `distil-small.en` (`166M`) for English and upgraded CPU segmentation/OCR (`FastVisualSegmenter` + `PP-OCRv6_tiny` at 720p). However, `main` still does not include `S4-base` lexical OCR aliases, and `distil-small.en` has not yet been benchmarked against `base.en` (`74M`) on our 50-video CPU suite:

| Target File (`main` @ `ae79129`) | Current State Observed on `main` | Exact Handover Action |
| :--- | :--- | :--- |
| `backend/app/pipeline/ingestion/asr.py` (`L102–L122`, `L215`, `L323`) | Defaults `ASR_MODEL` to **`"distil-small.en"`** (`166M`) when `ASR_LANGUAGE="en"` (else `"small"`), with `condition_on_previous_text=False` for `distil-*` models | Benchmark `distil-small.en` vs. **`base.en`** (`74M`) under `ASR_SHARE=0.4` CPU contention on our 50-video suite (or set `ASR_MODEL=base.en` if lighter RAM/RTF wins); retain `ASR_LANGUAGE="en"`, `ASR_BEAM_SIZE="1"`, `ASR_VAD_FILTER="1"`, and `cpu_threads` reload tracking. |
| `backend/app/pipeline/ingestion/ocr.py` (`L168–L173`, `L294–L302`, `L1041`) | Uses `PP-StructureV3OCREngine` with `PP-OCRv6_tiny` on CPU, `OCR_MAX_SIDE=1280` (720p), and incremental diff OCR | Optionally add a `fast_text` (`480p PP-OCRv6_tiny/small` without layout/formula models) pre-pass before ASR, or reuse `PPStructureV3OCREngine`'s extracted slide tokens during final index assembly. |
| `backend/app/pipeline/orchestrator.py` (`L272–L292`, `L314–L323`) | `segment_words()` assigns words by timestamp; `build_segment_index_text()` reads raw `asr_text` without slide lexical aliases | Run confidence-gated (`prob < 0.80`) [`PhoneticOCRCorrector`](../asr_benchmark/asr_pipeline.py#L171-L306) (skipping noisy/high-cut chalkboard intervals) and append non-destructive `search_aliases` inside `build_segment_index_text()`. |
| `backend/tests/unit/test_asr_engine.py` | Unit tests cover mock invariants, `distil-small.en` default, and `condition_on_previous_text` | Keep existing tests; port [`test_benchmark_helpers.py`](../asr_benchmark/test_benchmark_helpers.py) cases plus assertions that **`prob >= 0.80` never patches**, raw transcript text stays intact, and chalkboard intervals skip patching. |

---

– Antigravity. Gemini 4, Google, Antigravity IDE, accessed 23:16 on December 01, 2026, prompt: “Now make a handover report that have decomposition, abstraction (our architechture), pattern recognition (those pattern append by our research_on_ASR.md), the design (talk about CLI design).”, used to unify the `Reasearh_on_ASR` `lecture_stt` codebase, `asr_benchmark` CPU S4-base evaluations, and `origin/final-report` backend orchestrator into an updated CT handover report (`docs/asr_handover.md`) covering decomposition, layered abstraction, appended empirical patterns, and the `lecture-stt` v2 CLI specification; all cited schemas, flags, metrics, and code references were verified directly in workspace and branch files.
