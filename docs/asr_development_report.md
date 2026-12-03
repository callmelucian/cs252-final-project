# ASR Development Process & Empirical Validation Report

> **Course:** CS252 – Computational Thinking (AY 2026–2027)  
> **Project:** Prompt-Guided Navigation in Lecture Videos (Group 05)  
> **Branch:** `Chart/Graph-Processor` (converging toward `main`)  
> **Scope:** Complete end-to-end decision trail, experiments, and empirical validation for Module 2 (Automatic Speech Recognition), from initial Week 04 model survey through CPU-only OCR-assisted **`S4-base`** (`10`-video YouTube + **`40`-video MIT OCW** final scaling validation).  
> **Companion Artifacts:** [`docs/asr_handover.md`](./asr_handover.md) · [`asr_benchmark/run_benchmark.py`](../asr_benchmark/run_benchmark.py) · [`asr_benchmark/run_s4_10video_eval.py`](../asr_benchmark/run_s4_10video_eval.py) · [`docs/assets/asr_*.png`](./assets/) *(raw benchmark logs and checkpoints are gitignored/off-repo; all aggregate and milestone figures are tabulated in §§4.1–4.5)*.

---

## Executive Summary: Four-Phase Decision Progression

The ASR architecture evolved through four empirically gated phases as hardware assumptions tightened and lecture-specific bottlenecks emerged:

| Phase | Context / Constraint | Models / Strategies Evaluated | Audio Tested (Count & Duration) | Key Result & Decision |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 1** *(Week 04)* | Assumed consumer GPU (RTX 3060 12 GB); EN & VI offline/streaming | Faster-Whisper (`large-v3-turbo`), Std. OpenAI Whisper (`large-v3`), PhoWhisper (`small`/`large`), Vosk/Kaldi, NVIDIA Canary-1B | **0 local runs** (literature synthesis over TED-LIUM v3 ~452h, LibriSpeech 1,000h, VLSP 2020 ~150h, VIVOS 15h) | **Faster-Whisper (OpenAI Whisper via CTranslate2)** won EN Offline (`4.30/5.0`); PhoWhisper & Vosk deferred under EN-only offline scope. |
| **Phase 2A** *(Weeks 05–06)* | First real GPU test on **RTX 2050 4 GB VRAM** (60% VRAM cap) | `tiny`, `base`, `small`, `medium`, `large-v3-turbo`; 10 CLI settings | **Earnings-21: 2 files / 95.74 min (1.60h)** — `4320211.wav` (**54.76 min**, 5 sizes) + `4330115.mp3` (**40.98 min**, 10 CLI modes) | Silero VAD cuts errors (`16.96% → 15.63%` WER); `GPUManager` 60% cap fits all sizes up to `large-v3-turbo` (`85.55s`, `86.18%` Acc). |
| **Phase 2B** *(Week 07)* | Expanded multi-recording GPU benchmark (`earnings21/test-00000`) | `base`, `base.en`, `small`, `small.en` (`batch_size=32`) | **Earnings-21: 3 shared files (3.19h / 191.4m, 29,890 words)** + **10-file full run (10.75h / 645m)** | `base.en` (**81.64% Acc / 18.36% WER**, `58.24s`) beat multilingual `small` (**81.14% Acc / 18.86% WER**, `113.87s`) at **~2× speed** & **-1 GB VRAM**. |
| **Phase 3** *(Deployment Pivot)* | **No GPU available** in default Docker/laptops; backend initially kept `small` (244M) | `faster-whisper` CPU `int8` (`base` scaling + production `small` under `ASR_SHARE = 0.4` thread cap) | **4 Earnings-21 segments (`30s`, `5m`, `10m`, `15m` = 30.5 min)**, ln-extrapolated to **60 min** | CPU `batch=1` is **5.96× slower total / 12.57× slower pure inference** at 60m; pure-audio `small` (244M) is infeasible on CPU budgets. *(Note: `main` later shifted English default to `distil-small.en`.)* |
| **Phase 4A** *(CPU + 480p OCR)* | CPU-only (`4 threads`, `int8`, `beam=1`, `-l en`) + 480p `PP-OCRv6_small` | **8 strategies (`S1`–`S5`)** across `tiny.en` & `base.en` | **Tier 1:** ACL-6060 (**31 clips, 3.67m**) + TED-LIUM (**19 clips, 3.70m**); **Tier 2A:** SlideASR-Bench (**10 clips, 4.09m / 245.16s, 69 entities**) | **`S4-base`** (`base.en` + 480p OCR post-correct) ranked **#1 (`0.7249`)** (`16.64%` WER, `47.83%` recall, `7.01m`/60m); `hotwords` (`S3`/`S5`) caused `2.3×` CPU slowdown. |
| **Phase 4B** *(10-Video Validation)* | Head-to-head CPU validation on YouTube lectures (gitignored `output/asr_benchmark/s4_10video_eval`) | **`S4-tiny`** vs. **`S4-base`** | **10 YouTube videos (~5m each = 50.72 min / 3,043.0s)**: 5 `with_slide` (`25.37m`) + 5 `no_slide` (`25.35m`), 300 tech keywords | **`S4-base`** won **9/10** videos (**5.75% Mean WER**, **94.33% Tech KW Recall**, **6.16 min/hr** CPU runtime). |
| **Phase 4C** *(40-Video Final Validation)* | Large-scale MIT OCW validation (archived off-repo in `s4_40video_ocw` due to disk size) | **`S4-tiny`** vs. **`S4-base`** (10-seg checkpoints `10→40`) | **40 MIT OCW videos (~5m each = 202.29 min / 12,137.4s)**: 20 `with_slide` (`101.03m`) + 20 `no_slide` (`101.26m`), **1,200 keywords**, 29,575 words | **`S4-base`** won **28/40** clips (**37/50** combined) — **7.58% Mean WER** (`6.76%` raw), **91.92% KW Recall**, **4.40 min/hr** (`RTF = 0.060`). |

---

## Phase 1: Initial Candidate Model Survey & Selection (Week 04)

*Source branch: `Reasearh_on_ASR` (`docs/Week04/asr_for_lecture_videos_report.md`, `docs/Week04/prototype_feasibility_check.py`, `docs/Week05/report.md`)*  
*Evaluated on: **0 local audio runs** — pre-execution benchmark synthesis across published corpora (**TED-LIUM v3** ~452h, **LibriSpeech** 1,000h, **Common Voice**, **Bud500** 500h, **VLSP 2020** ~100–200h, **VIVOS** 15h).*

### 1.1 Candidate Models Evaluated
Under the initial assumption of an available **NVIDIA RTX 3060 (12 GB VRAM)**, Google Colab T4 (15 GB), or Kaggle P100/T4 (16 GB), we surveyed four primary ASR model families plus one English leaderboard contender:

1. **Faster-Whisper (OpenAI Whisper via CTranslate2)** — `SYSTRAN/faster-whisper` (base `openai/whisper`, trained on 680,000 hours of multilingual web audio; INT8/FP16 quantization; `large-v3-turbo` and `large-v3`).
2. **Standard OpenAI Whisper** — `openai/whisper` (PyTorch reference implementation of `large-v3`; later removed from backend dependencies on `main` via commit `5dddd8d`).
3. **PhoWhisper (VinAI)** — `VinAIResearch/PhoWhisper` (Whisper fine-tuned on 844 hours of Vietnamese audio; `small` achieves 6.33% WER on VIVOS and 15.93% WER on VLSP 2020 Task 1).
4. **Vosk / Kaldi** — `alphacep/vosk-api` / `kaldi-asr/kaldi` (~500 MB RAM footprint; specialized for low-resource online word-by-word streaming, lower accuracy on complex academic vocabulary).
5. **NVIDIA Canary-1B / Canary-Qwen** — `NVIDIA/NeMo` (`nvidia/canary-1b`, trained on 234,000 hours of English speech; 5.63% Open ASR Leaderboard average WER, 1.6% on LibriSpeech Clean; noted as an accurate English option, though Faster-Whisper offered much simpler consumer deployment).
*(Later architectural records on `main` — `docs/final-report/sections/03_iterative_ct_tradeoffs.tex` and `adr/v1-pipeline-implementation-and-model-selection.md` — also rejected paid cloud ASR APIs for cost/privacy and kept `Whisper.cpp` as a swappable interface option.)*

### 1.2 Multi-Criteria Weighted Ranking (Runtime/Speed & Accuracy)
Models were scored on a 1–5 scale using the Week 04 weighting formula:
$$\text{Score} = 0.45 \times \text{Accuracy} + 0.40 \times \text{Speed (Runtime)} + 0.15 \times \text{Memory}$$

| Scenario | Model | Speed / Runtime (1–5) | Accuracy (1–5) | Memory (1–5) | Weighted Score | Outcome |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **English Offline** *(No FT)* | **Faster-Whisper (`large-v3-turbo`)** | **4.0** | **5.0** | 3.0 | **4.30** | **Selected** |
| **English Offline** *(No FT)* | Vosk (English) | 5.0 | 3.0 | 5.0 | 4.10 | Lower accuracy on technical lectures |
| **English Offline** *(No FT)* | Standard OpenAI Whisper (`large-v3`) | 2.0 | 5.0 | 2.0 | 3.35 | Rejected (slower & heavier than CTranslate2) |
| **Vietnamese Offline** | PhoWhisper (`small`) | 5.0 | 3.5 | 5.0 | **4.325** | Deferred (scope locked to English) |
| **Vietnamese Offline** | Faster-Whisper (`large-v3`) | 4.0 | 4.0 | 3.0 | 3.85 | Deferred |
| **Vietnamese Offline** | PhoWhisper (`large`) | 3.0 | 5.0 | 2.0 | 3.75 | Deferred |
| **Online Streaming** | Vosk (Streaming) | 5.0 | 3.5 | 5.0 | **4.325** | Not needed (offline indexing chosen) |
| **Online Streaming** | Faster-Whisper (VAD chunks) | 3.0 | 4.5 | 3.0 | 3.675 | Offline ingestion preferred |

![Phase 1 Candidate ASR Model Ranking — Runtime/Speed vs. Accuracy](./assets/asr_phase1_candidate_bars.png)

**Phase 1 Decision:** Adopt **Faster-Whisper (OpenAI Whisper via CTranslate2)** for English offline transcription. Once the project scope locked strictly to *English prompts on English lecture videos* ([`current-project-proposal.md`](./current-project-proposal.md)), Vietnamese PhoWhisper and online streaming (Vosk) were deferred.

---

## Phase 2A: First Empirical GPU Benchmarks on Earnings-21 (2 Recordings, 95.74 Min)

*Source branch: `Reasearh_on_ASR` (`lecture_stt/scripts/evaluate_accuracy.py`, `run_eval_4320211.py`, `evaluate_all_models.py`)*  
*Tested on: **2 Earnings-21 recordings totaling 95.74 min (1.60 hours)** on an **NVIDIA GeForce RTX 2050 (4,096 MiB VRAM)**.*

1. **Five-Model Scaling on `4320211.wav` (Monro Inc — 1 recording, 54.76 min / 3,285.82 s, 8,706 reference words)** under `GPUManager` **60% VRAM Cap** auto-tuning (`int8_float16`, `beam_size=1`, `--no-vad`):

| Model | Params | Batch (`60%` Cap) | Runtime (s) | Speedup | Peak VRAM (4 GB) | Edits (`8,706` ref) | WER (%) | Accuracy (`100 - WER`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `tiny` | 39M | 32 | **`14.15 s`** | `232.2×` | `1,411.4 MB` (`34.5%`) | 2,394 | 27.50% | **72.50%** |
| `base` | 74M | 32 | **`18.72 s`** | `175.5×` | `1,507.4 MB` (`36.8%`) | 1,932 | 22.19% | **77.81%** |
| `small` | 244M | 32 | **`39.60 s`** | `83.0×` | `1,603.4 MB` (`39.1%`) | 1,789 | 20.55% | **79.45%** |
| `medium` | 769M | 15 | **`91.23 s`** | `36.0×` | `2,243.4 MB` (`54.8%`) | 1,059 | 12.16% | **87.84%** |
| `large-v3-turbo` | 800M | 13 | **`85.55 s`** | `38.4×` | `2,243.4 MB` (`54.8%`) | 1,203 | 13.82% | **86.18%** |

2. **Companion CLI Ablation on `4330115.mp3` (Culp Inc — 1 recording, 40.98 min / 2,458.90 s, 6,602 reference words; `evaluate_accuracy.py`):**
   - `tiny` CUDA `int8_float16` baseline (`beam=1`, Silero VAD on): **84.37% Accuracy (`15.63%` WER**, 1,032 edits).
   - Forcing `-l en`: **84.43% Accuracy (`15.57%` WER**, 1,028 edits) — eliminated language-detection drift.
   - Disabling VAD (`--no-vad`): **83.04% Accuracy (`16.96%` WER**, 1,120 edits) — confirmed Silero VAD prevents silence errors.
   - Scaling up to `base` (`setting_10b`): **86.82% Accuracy (`13.18%` WER**, 870 edits).

![Phase 2A First Earnings-21 GPU Benchmark — Runtime & Accuracy](./assets/asr_phase2a_earnings21_1rec.png)

**Phase 2A Finding:** On GPU with the 60% VRAM cap, all five Whisper models stayed under budget (`34.5%–54.8%` VRAM). However, `small` (`39.60s`, `79.45%` Acc) cost `2.1×` the runtime of `base` (`18.72s`, `77.81%` Acc) for only `+1.64 pp` accuracy, motivating a larger multi-recording benchmark with Sub/Del/Ins error decomposition.

---

## Phase 2B: Expanded Multi-Recording Earnings-21 Benchmark (3 Files = 3.19h; 10 Files = 10.75h)

*Source: [`docs/asr_handover.md`](./asr_handover.md) §4.2 & [`docs/assets/asr_runtime_hardware_validation.png`](./assets/asr_runtime_hardware_validation.png)*  
*Tested on: **3 shared recordings (`earnings21/test-00000` #0–#2, 3.19 hours / 191.4 min, 29,890 reference words)** + **full 10-recording GPU run (`earnings21/test-00000` #0–#9, 10.75 hours / 645.0 min)** on RTX 2050 4 GB (`batch_size=32`).*

To test on substantially more data and decompose **Substitutions / Deletions / Insertions (S/D/I)** via `jiwer`, we ran the Week 07 benchmark across `base`, `base.en`, `small`, and `small.en`:

| Model | Scope | Runtime (3.19h) | Speedup | Sub (%) | Del (%) | Ins (%) | Micro WER | Micro Accuracy | Peak VRAM (4 GB) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `base` | Multilingual | **`49.09s`** | `233.95×` | `6.59%` | `12.22%` | `2.46%` | `21.28%` | **78.72%** | `2,555.5 MiB` (`62.4%`) |
| **`base.en`** | **English-only** | **`58.24s`** | `197.21×` | `6.04%` | **`10.23%`** | `2.09%` | **`18.36%`** | **`81.64%`** | **`2,547.5 MiB` (`62.2%`)** |
| `small` | Multilingual | **`113.87s`** | `100.86×` | `4.85%` | `11.69%` | `2.31%` | `18.86%` | **81.14%** | `3,539.5 MiB` (`86.4%`) |
| `small.en` | English-only | **`119.24s`** | `96.32×` | `4.62%` | `12.48%` | `1.04%` | `18.14%` | **81.86%** | `3,419.5 MiB` (`83.5%`) |

*(Full **10-recording, `10.75-hour`** GPU run: `base` = **75.03% Accuracy** [`24.97%` WER] at `217.43×` RT and `2,651.5 MiB` / `64.7%` VRAM; `small` = **78.82% Accuracy** [`21.18%` WER] at `96.56×` RT and `3,539.5 MiB` / `86.4%` VRAM.)*

![Phase 2B Expanded Multi-Recording Earnings-21 Benchmark — Runtime & Accuracy](./assets/asr_phase2b_earnings21_multi.png)

*(See also [`asr_runtime_hardware_validation.png`](./assets/asr_runtime_hardware_validation.png) for the full 4-panel Sub/Del/Ins and fixed-batch vs. auto-tuned VRAM breakdown.)*

**Phase 2B Findings:**
1. **English-only `base.en` (`81.64%` Acc / `18.36%` WER) beat multilingual `small` (`81.14%` Acc / `18.86%` WER)** while running **~2× faster** (`58.24s` vs. `113.87s`) and saving **~1 GB VRAM**.
2. **Deletions (`10.2%–12.5%`) and Substitutions (`4.6%–6.6%`) drive ~90% of all errors**, pointing directly toward VAD/boundary tuning and slide vocabulary assistance.

---

## Phase 3: No-GPU Constraint → CPU Pivot & Infeasibility of Pure-Audio `small`

*Sources: `main` (`docker-compose.yml` commit `7771866`, `backend/app/pipeline/ingestion/asr.py`, `backend/app/core/hardware.py`), [`docs/asr_handover.md`](./asr_handover.md) §4.1, [`docs/assets/asr_cpu_gpu_scaling.png`](./assets/asr_cpu_gpu_scaling.png)*  
*Tested on: **4 Earnings-21 audio segments (`30s`, `5 min`, `10 min`, `15 min` = 30.5 min total)**, ln-extrapolated to **60 min**.*

### 3.1 What Changed in Deployment
When integrating the full application for student laptops and Docker (`docker-compose.yml`), **no NVIDIA GPU could be assumed by default** (GPU support was moved to an opt-in override `docker-compose.gpu.yml`). `FasterWhisperASREngine` fell back automatically to **CPU `int8`**, yet the backend configuration initially stuck with **`small` (244M parameters)** (`beam_size=1`, `vad_filter=True`, `language="en"`) while capping ASR to **`ASR_SHARE = 0.4`** of the per-job CPU thread budget (`hardware.py`) so concurrent video/OCR/embedding stages would not freeze the host.

*(Update on `main` at `ae79129`: PR #12 later migrated `backend/app/pipeline/ingestion/asr.py` from `small` to `distil-small.en` (`166M`) for English with `condition_on_previous_text=False`, and moved segmentation/OCR to `FastVisualSegmenter` + `PP-OCRv6_tiny` at 720p; see [`docs/asr_handover.md`](./asr_handover.md) §4.3 for how `S4-base` compares and converges.)*

### 3.2 CPU vs. GPU Runtime Scaling Test
Benchmarking `base` (`74M`, `language="en"`, `beam_size=1`, `vad_filter=False`) across the 4 duration slices revealed how sharply CPU (`int8`, `batch=1`) diverges from GPU (`int8_float16`, `batch=32`):

| Audio Duration $t$ | GPU Total (Pure Inf.) | CPU Total (Pure Inf.) | CPU / GPU (Total) | CPU / GPU (Pure Inf.) |
| :--- | :---: | :---: | :---: | :---: |
| **30s** ($0.5\text{ min}$) | `3.611s` (`1.398s`) | `3.510s` (`2.868s`) | `0.97×` | `2.05×` |
| **5 min** ($300\text{s}$) | `5.128s` (`1.690s`) | `12.554s` (`11.839s`) | `2.45×` | `7.01×` |
| **10 min** ($600\text{s}$) | `6.152s` (`2.760s`) | `24.544s` (`23.796s`) | `3.99×` | `8.62×` |
| **15 min** ($900\text{s}$) | `7.193s` (`3.665s`) | `35.860s` (`35.078s`) | `4.99×` | `9.57×` |
| **60 min** *(ln-fit forecast)* | — | — | **`5.96×`** ($R^2 = 0.894$) | **`12.57×`** ($R^2 = 0.9996$) |

![ASR CPU/GPU Runtime Ratio vs. Audio Duration](./assets/asr_cpu_gpu_scaling.png)

### 3.3 Why Sticking with Pure-Audio `small` on CPU Was Infeasible
*(Note: The external report `25125048_W07_01/Exercise01/report.md` cited in [`docs/asr_handover.md`](./asr_handover.md) is outside this repository; the analysis below cites only measurements observed inside `Final_Project`.)*

1. **Prohibitive CPU Latency Under Multi-Stage Contention:** Because CPU `int8` runs unbatched (`batch=1`), runtime scales linearly with lecture duration. Even `base` (74M) incurs a **12.57× pure-inference slowdown** (~2.4 min total at 60m), whereas `small` (244M, ~3.3× more parameters) ran **~2× slower** than `base` in shared benchmarks—pushing 60–90 minute lectures into heavy CPU bottlenecks when capped by `ASR_SHARE = 0.4` alongside PySceneDetect, `PP-StructureV3`, and SigLIP 2.
2. **Unfixed Domain Terminology Errors:** Pure-audio ASR—even at `small` / `small.en`—still incurred **18.14%–21.18% WER** on Earnings-21 and substituted technical terms, course codes, and proper nouns that appear verbatim on slides.
3. **Design Insight ([`docs/asr_handover.md`](./asr_handover.md) Patterns 1–3):** Drop the 244M pure-audio bottleneck in favor of lightweight English-only models (`tiny.en` / `base.en`) paired with **cheap 480p Slide OCR to recover technical vocabulary**.

---

## Phase 4: OCR-Assisted CPU ASR Evaluation & Selecting `S4-base`

*Sources: [`asr_benchmark/run_benchmark.py`](../asr_benchmark/run_benchmark.py), [`asr_benchmark/run_s4_10video_eval.py`](../asr_benchmark/run_s4_10video_eval.py), and gitignored local run outputs under `output/asr_benchmark/` (`final_summary.md`, `s4_10video_eval/report.md`)*

All Phase 4 experiments were executed under strict CPU constraints: **4 CPU threads** (of 12 cores), `int8`, `beam_size=1`, `vad_filter=True`, `language="en"`.

### 4.1 Tier 1 Pure-Audio CPU Baseline (`S2: tiny.en` vs. `S1: base.en`)
*Source: local run log `output/asr_benchmark/phase_2_tier1.md` (gitignored; values tabulated below)*  
*Tested on: **50 clips totaling 442.36 s (7.37 min)** across **ACL-6060** (**31 clips, 220.49 s**) and **TED-LIUM** (**19 clips, 221.87 s**).*

| Dataset | Scope | Strategy | Model | Dur (s) | ASR Time (s) | CPU RTF | Est 60m | WER (%) | Sub / Del / Ins (%) |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`acl6060`** (`ymoslem/acl-6060`, 31 clips) | Technical NLP talks | `S2` | `tiny.en` | 220.5 | `5.95s` | `0.027` | `1.63m` | `16.84%` | `7.29 / 8.51 / 1.04` |
| **`acl6060`** (`ymoslem/acl-6060`, 31 clips) | Technical NLP talks | **`S1`** | **`base.en`** | 220.5 | `9.96s` | `0.045` | `2.72m` | **`12.15%`** | `7.29 / 3.99 / 0.87` |
| **`tedlium`** (`tedlium-data`, 19 clips) | General TED talks | `S2` | `tiny.en` | 221.9 | `6.13s` | `0.028` | `1.67m` | `4.49%` | `2.84 / 1.50 / 0.15` |
| **`tedlium`** (`tedlium-data`, 19 clips) | General TED talks | **`S1`** | **`base.en`** | 221.9 | `10.63s` | `0.048` | `2.89m` | **`4.19%`** | `2.69 / 1.20 / 0.30` |

**Result:** On technical academic speech (`acl6060`), `base.en` reduced WER by **4.69 pp** (halving deletions `8.51% → 3.99%`) while running at **~22× real-time** (`2.72 min` per 60-min lecture) on 4 CPU threads.

### 4.2 480p OCR Pre-Pass Selection (`fast_text` vs. `structure`)
*Source: local run log `output/asr_benchmark/phase_3_ocr_prepass.md` (gitignored; values tabulated below)*  
*Tested on: **10 English slide images (`1280×720` → `853×480`)** from `RUIH/SlideASR-Bench`.*

| OCR Mode | Engine | Cold Load | Infer Total (10 slides) | s/Slide @ 480p | Est 40 Slides | Entities Found in OCR | RSS Memory |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`fast_text`** *(Selected)* | `PP-OCRv6_small` | `2.83s` | `17.81s` | **`1.78s`** | **`1.19m`** | `78.3%` | **`1,224.2 MB`** |
| `structure` | `PP-StructureV3` + `FormulaNet-S` | `18.64s` | `49.74s` | `4.97s` | `3.32m` | `100.0%` | `2,981.3 MB` |

**Choice:** **`fast_text`** was chosen as the OCR pre-pass for ASR assistance because it runs **2.8× faster per slide** (`1.78s` vs. `4.97s`) and uses **2.4× less RAM** (`1.22 GB` vs. `2.98 GB`).

### 4.3 Phase 4A: Tier 2A Strategy Matrix (`S1`–`S5`) on `SlideASR-Bench`
*Sources: local run logs `output/asr_benchmark/phase_4_tier2a.md` and `output/asr_benchmark/final_summary.md` (gitignored; reproduced below)*  
*Tested on: **10 English slide+audio clips totaling 4.09 min (245.16 s, 69 target domain entities)** from `RUIH/SlideASR-Bench`, extrapolated to a 60-min (40-slide) lecture.*

Five strategy families (8 runs total) compared pure audio (`S1`, `S2`), pre-ASR `hotwords` (`S3`), post-ASR `PhoneticOCRCorrector` (`S4`), and combined `hotwords + post-correct` (`S5`), ranked by:
$$\text{Score} = 0.55 \times (0.6 \cdot \text{NormWER} + 0.4 \cdot \text{EntityRecall}) + 0.45 \times \text{NormSpeed}_{60\text{m}}$$

| Rank | Strategy | Model | OCR Assist Method | ASR (s) | Post (s) | CPU RTF | Est 60m (40 slides) | WER (%) | Sub / Del / Ins (%) | Entity Recall | Weighted Score |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | **`S4-base`** | `base.en` | **480p OCR phonetic post-correct** | `23.53s` | `0.026s` | `0.096` | **`7.01m`** | **`16.64%`** | `9.9 / 5.1 / 1.6` | **`47.83%` (33/69)** | **`0.7249`** |
| **2** | `S4-tiny` | `tiny.en` | 480p OCR phonetic post-correct | `12.07s` | `0.034s` | `0.049` | `4.21m` | `21.48%` | `12.3 / 6.0 / 3.1` | `47.83%` (33/69) | `0.6977` |
| **3** | `S1` | `base.en` | None (pure audio) | `23.53s` | `0.000s` | `0.096` | `5.77m` | `18.52%` | `11.7 / 4.7 / 2.1` | `33.33%` (23/69) | `0.6885` |
| **4** | `S2` | `tiny.en` | None (pure audio) | `12.07s` | `0.000s` | `0.049` | `2.97m` | `23.49%` | `14.8 / 5.5 / 3.2` | `31.88%` (22/69) | `0.6544` |
| **5** | `S5-tiny` | `tiny.en` | `hotwords` + post-correct | `13.78s` | `0.025s` | `0.056` | `4.63m` | `26.85%` | `10.7 / 13.3 / 2.8` | `44.93%` (31/69) | `0.5213` |
| **6** | `S3-tiny` | `tiny.en` | `hotwords` only | `13.78s` | `0.000s` | `0.056` | `4.62m` | `28.19%` | `12.2 / 12.8 / 3.2` | `30.43%` (21/69) | `0.4515` |
| **7** | `S5-base` | `base.en` | `hotwords` + post-correct | `53.34s` | `0.025s` | `0.218` | `14.31m` | `17.05%` | `9.9 / 5.1 / 2.0` | `56.52%` (39/69) | `0.4426` |
| **8** | `S3-base` | `base.en` | `hotwords` only | `53.34s` | `0.000s` | `0.218` | `14.30m` | `17.99%` | `11.0 / 4.7 / 2.3` | `43.48%` (30/69) | `0.3875` |

![Phase 4A (1/2): CPU Strategy Matrix — Slide Entity Recall & WER Error Breakdown](./assets/asr_phase4a_wer_recall.png)

![Phase 4A (2/2): Accuracy–Speed Trade-off & Weighted Strategy Ranking](./assets/asr_phase4a_pareto_ranking.png)

**Why `S4-base` Won and `S3`/`S5` Were Eliminated:**
- **`S4-base` vs. `S1` (No OCR):** `PhoneticOCRCorrector` reduced WER by **1.88 pp** (`18.52% → 16.64%`), boosted entity recall by **+14.50 pp** (`33.33% → 47.83%`), and added only **`0.026s`** post-processing overhead.
- **Why `S3` / `S5` (`hotwords`) failed on CPU:** Injecting OCR `hotwords` into Whisper's decoder more than **doubled `base.en` CPU decoding time** (`23.53s → 53.34s`, inflating 60m estimate from `7.01m` to `14.31m`) and destabilized `tiny.en` (spiking deletions `5.5% → 12.8%–13.3%`, raising WER to `26.85%–28.19%`).

### 4.4 Phase 4B: Final 10-Video Real Lecture Validation (`S4-tiny` vs. `S4-base`)
*Source: gitignored local run outputs `output/asr_benchmark/s4_10video_eval/report.md` and `phase_c_results.json` (generated by [`asr_benchmark/run_s4_10video_eval.py`](../asr_benchmark/run_s4_10video_eval.py))*  
*Tested on: **10 equal-length (~5 min each) technical YouTube lecture segments totaling 50.72 min (3,043.0 s, 300 target keywords)** snapped to human-authored VTT cues, segmented via PySceneDetect (`threshold=8.0`) + `dHash64` reuse + 480p `PP-OCRv6_small`.*

- **5 `with_slide` (`25.37 min` / `1,522.1 s`):** `CS231n_L9_slides` (`304.5s`), `CS231n_L1_slides` (`305.1s`), `MIT_6S191_L1_slides` (`305.4s`), `MIT_6S191_L2_slides` (`303.2s`), `StatQuest_PCA_slides` (`303.9s`).
- **5 `no_slide` (`25.35 min` / `1,520.9 s`):** `MIT_1806_L1_chalk` (`303.8s`), `MIT_6006_L1_chalk` (`303.5s`), `Numberphile_Riemann_paper` (`305.8s`), `Computerphile_SQL_talk` (`301.9s`), `3B1B_Attention_anim` (`305.9s`).

| Strategy | Model | Group | Dur (s) | ASR (s) | OCR (s) | CPU RTF | Est 60m | Mean WER | Raw WER | Sub / Del / Ins (%) | Tech KW Recall | Patches |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `S4-tiny` | `tiny.en` | `with_slide` (5) | 1522.1 | 72.08s | 43.87s | `0.047` | `4.45m` | `5.73%` | `4.49%` | `3.7 / 1.1 / 0.9` | `90.67%` (136/150) | 57 |
| `S4-tiny` | `tiny.en` | `no_slide` (5) | 1520.9 | 61.79s | 212.80s | `0.041` | `4.30m` | `9.53%` | `9.48%` | `5.5 / 2.0 / 2.0` | `93.33%` (140/150) | 10 |
| `S4-tiny` | `tiny.en` | **ALL (10)** | **3043.0** | **133.87s** | **256.66s** | **`0.044`** | **`4.37m`** | **`7.63%`** | `6.98%` | `4.6 / 1.5 / 1.5` | `92.0%` (276/300) | 67 |
| **`S4-base`** | **`base.en`** | `with_slide` (5) | 1522.1 | 106.76s | 43.87s | `0.070` | `5.80m` | **`5.04%`** | `4.08%` | `3.2 / 1.0 / 0.8` | **`92.67%` (139/150)** | 57 |
| **`S4-base`** | **`base.en`** | `no_slide` (5) | 1520.9 | 118.28s | 212.80s | `0.078` | `6.52m` | **`6.45%`** | `6.36%` | `3.2 / 1.6 / 1.7` | **`96.0%` (144/150)** | 6 |
| **`S4-base`** | **`base.en`** | **ALL (10)** | **3043.0** | **225.04s** | **256.66s** | **`0.074`** | **`6.16m`** | **`5.75%`** | `5.22%` | `3.2 / 1.3 / 1.2` | **`94.33%` (283/300)** | 63 |

![Phase 4B (1/2): Per-Video WER Comparison — S4-tiny vs. S4-base](./assets/asr_phase4b_per_video_wer.png)

![Phase 4B (2/2): Aggregate Performance — Technical Keyword Recall, Mean WER & 60-Min Runtime](./assets/asr_phase4b_aggregate_summary.png)

**Validation Takeaways & Honest Error Analysis:**
1. **`S4-base` decisively beat `S4-tiny`:** It achieved lower WER on **9 of 10** segments (`5.75%` vs. `7.63%` mean WER), reached **94.33% Technical Keyword Recall**, avoided `S4-tiny`'s **`19.27%` WER** collapse on `Numberphile_Riemann_paper` (`9.42%` with `S4-base`), and kept estimated 60-minute lecture processing at **`6.16 min`** (`RTF = 0.074`).
2. **Recall Gain vs. Over-Patching Trade-off:** On slide-heavy lectures, OCR patching improved technical entity recall markedly—for example, `CS231n_L1_slides` jumped from **`76.67%` raw to `96.67%` patched** (`+20.0 pp`, fixing `"CS 131"` → `"CS131"`, `"Nieblaise"` → `"Niebles"`, `"Sotcher"` → `"Socher"`, `"Saverasi"` → `"Savarese"`). However, on clean lecture speech (`4.08%` raw WER on `with_slide`), `PhoneticOCRCorrector` still patched some high-probability common words (`prob ≥ 0.88`, e.g., `"recent"` → `"ResNet"` at `prob=0.988`, `"course"` → `"Courses"` at `prob=0.999`) against noisy OCR tokens (`"eD-e"`), slightly increasing overall WER (`5.22%` raw → `5.75%` patched).

---

### 4.5 Phase 4C: Final 40-Video Scaling Validation on MIT OpenCourseWare (`S4-tiny` vs. `S4-base`)
*Archive Note: Raw downloaded clips and JSON artifacts were stored off-repo (`s4_40video_ocw/` containing `report.md`, `phase_a_manifest.json`, `phase_b_ocr.json`, `phase_c_results.json`, `checkpoints/`, and `run.log`) due to repository size limits; all summary metrics and checkpoints are reproduced below.*  
*Tested on: **40 additional equal-length (~5 min each, `298.6s–306.1s`) real MIT OCW lectures totaling `202.29 min` (`12,137.4 s`), `29,575` reference words, and `1,200` technical keywords (`30`/clip)**.*

To validate `S4-tiny` vs. `S4-base` at `4×` scale without YouTube's `HTTP 429` bot-gating or auto-caption quality issues, [`run_s4_10video_eval.py`](../asr_benchmark/run_s4_10video_eval.py) was extended (`--per-category 20`, `--checkpoint-every 10`, direct `ocw` fetcher stripping speaker prefixes such as `ANA BELL:` / `GILBERT STRANG:` / `PROFESSOR:` and CC cards) to pair **official human-authored MIT OCW `.vtt` transcripts** with direct Archive.org `.mp4` HTTP range clips:

- **20 `with_slide` (`101.03 min` / `6,061.8 s`, `15,763` ref words):** `MIT 6.0001` Python (`6` clips), `MIT 6.004` Computation Structures (`7` clips), `MIT RES.6-012` Probability (`7` clips).
- **20 `no_slide` / Chalkboard (`101.26 min` / `6,075.6 s`, `13,812` ref words):** `MIT 18.06` Linear Algebra (`5` clips), `MIT 6.006` Algorithms (`4` clips), `MIT 6.046J` Design & Analysis (`3` clips), `MIT 6.858` Computer Systems Security (`4` clips), `MIT 18.065` Matrix Methods in Data Analysis (`4` clips).
- *(Phase A download & clipping completed in `869.54s` with automatic backup failover on 2 timed-out streams; Phase B ran in `372.82s` total wall time including `7.66s` model load and `316.84s` pure 480p `PP-OCRv6_small` OCR summed across clips; Phase C ran all `80` ASR+patch passes in `1,147.23s`.)*

#### 1. Aggregate Summary Across 40 MIT OCW Lectures (`202.29 Min`)
| Strategy | Model | Group | Total Dur (s) | ASR (s) | OCR (s) | Post (s) | CPU ASR RTF | Est 60m (40 slides) | Mean WER (%) | Raw WER (%) | Sub / Del / Ins (%) | Patched KW Recall (Raw KW) | Patches |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `S4-tiny` | `tiny.en` | `with_slide` (20) | 6,061.8 | 221.33s | 101.01s | 0.188s | `0.037` | `3.16m` | `7.94%` | `7.05%` | `4.6 / 1.4 / 2.0` | `88.33%` (530/600) [`89.00%`] | 199 |
| `S4-tiny` | `tiny.en` | `no_slide` (20) | 6,075.6 | 199.64s | 215.83s | 0.133s | `0.033` | `2.66m` | `8.77%` | `7.94%` | `3.5 / 3.2 / 2.0` | `94.17%` (565/600) [`95.00%`] | 103 |
| `S4-tiny` | `tiny.en` | **ALL (40)** | **12,137.4** | **420.97s** | **316.84s** | **0.321s** | **`0.035`** | **`2.91m`** | **`8.36%`** | `7.49%` | `4.1 / 2.3 / 2.0` | `91.25%` (1,095/1,200) [`92.00%`] | 302 |
| **`S4-base`** | **`base.en`** | `with_slide` (20) | 6,061.8 | 369.00s | 101.01s | 0.170s | `0.061` | `4.62m` | **`7.48%`** | `6.61%` | `4.0 / 1.3 / 2.2` | **`89.00%`** (534/600) [`90.33%`] | 177 |
| **`S4-base`** | **`base.en`** | `no_slide` (20) | 6,075.6 | 353.67s | 215.83s | 0.144s | `0.058` | `4.18m` | **`7.68%`** | `6.90%` | `3.0 / 2.8 / 1.9` | **`94.83%`** (569/600) [`95.50%`] | 102 |
| **`S4-base`** | **`base.en`** | **ALL (40)** | **12,137.4** | **722.67s** | **316.84s** | **0.313s** | **`0.060`** | **`4.40m`** | **`7.58%`** | **`6.76%`** | **`3.5 / 2.1 / 2.0`** | **`91.92%` (1,103/1,200) [`92.92%`]** | **279** |

#### 2. Cumulative 10-Segment Checkpoints (`10 → 20 → 30 → 40`, from off-repo `checkpoints/`)
| Checkpoint | Strategy | Total Dur | ASR (s) | Est 60m | Mean WER (%) | Raw WER (%) | Tech KW Recall | Checkpoint File |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `10/40` (5/5) | `S4-tiny` / **`S4-base`** | 3,041.8 s (`50.7m`) | `80.78s` / **`148.36s`** | `2.26m` / **`3.60m`** | `8.98%` / **`7.98%`** | `8.03%` / `7.00%` | `90.33%` / **`91.33%`** | `checkpoint_10.md` *(off-repo)* |
| `20/40` (10/10) | `S4-tiny` / **`S4-base`** | 6,075.0 s (`101.3m`) | `164.62s` / **`294.72s`** | `2.38m` / **`3.67m`** | `8.40%` / **`7.40%`** | `7.55%` / `6.54%` | `91.50%` / **`92.17%`** | `checkpoint_20.md` *(off-repo)* |
| `30/40` (15/15) | `S4-tiny` / **`S4-base`** | 9,102.0 s (`151.7m`) | `288.31s` / **`513.82s`** | `2.70m` / **`4.19m`** | `8.28%` / **`7.67%`** | `7.54%` / `6.93%` | `91.33%` / **`91.78%`** | `checkpoint_30.md` *(off-repo)* |
| `40/40` (20/20) | `S4-tiny` / **`S4-base`** | 12,137.4 s (`202.3m`) | `420.97s` / **`722.67s`** | `2.91m` / **`4.40m`** | `8.36%` / **`7.58%`** | `7.49%` / `6.76%` | `91.25%` / **`91.92%`** | `checkpoint_40.md` *(off-repo)* |

![Phase 4C (1/2): Per-Course Mean WER Across 40 MIT OCW Lectures — S4-tiny vs. S4-base](./assets/asr_phase4c_ocw40_course_wer.png)

![Phase 4C (2/2): Cumulative 10 to 40 Checkpoint Stability — Runtime & Accuracy](./assets/asr_phase4c_ocw40_checkpoints.png)

#### 3. Phase 4C & Combined 50-Video (`253.01 Min`) Synthesis
1. **`S4-base` Confirmed as Final Winner at Scale:** Across the 40 MIT OCW segments, `S4-base` outperformed `S4-tiny` head-to-head on **28/40** clips (`11` `S4-tiny`, `1` tie), reducing overall Mean WER by **0.78 pp** (`7.58%` vs. `8.36%`, and cutting `S4-tiny` collapses on fast/algorithmic talks such as `MIT 6.046J` from `9.49% → 5.62%`). Pooling Phase 4B (10 YouTube) + Phase 4C (40 MIT OCW) gives **`50` technical videos (`15,180.4 s` / `253.01 min` = `4.22 hours`, `1,500` keywords)**:
   - **`S4-base` (50 videos):** **`37/50`** pairwise wins · **`7.21%`** Mean WER (`6.45%` raw) · **`92.40%`** KW Recall (`92.80%` raw) · **`4.75 min/hr`** est. CPU runtime (`RTF = 0.0624`).
   - **`S4-tiny` (50 videos):** `12/50` pairwise wins · `8.21%` Mean WER (`7.39%` raw) · `91.40%` KW Recall (`91.87%` raw) · `3.20 min/hr` est. CPU runtime (`RTF = 0.0365`).
2. **Root Cause of Un-gated OCR Over-Patching Revealed at Scale:** Comparing raw vs. patched scores across `50` videos isolates two distinct behaviors of `PhoneticOCRCorrector`:
   - *Beneficial low-confidence fixes:* On uncertain acoustic tokens, OCR recovery directly fixes domain vocabulary—e.g., `MIT_60001_py_10_lecture_12_searching_and_sorti_S4-base.json` fixed `"faults"` (`prob=0.16` and `prob=0.721`) → `"False"` (`3.15% → 2.97%` WER), just as Phase 4B `CS231n_L1` jumped `+20.0 pp` keyword recall.
   - *Harmful high-confidence overwrites:* When `prob` was already `≥ 0.90`, phonetic matching overwrote correct common English words with slide or noisy chalkboard words—e.g., `MIT_6004_arch_05_activation_records_and_stacks__S4-tiny.json` replaced `"call"` (`prob=0.94–0.996`) → `"callee"` and `"created"` (`prob=0.999`) → `"creates"` (`8.96% → 11.43%` WER), while chalkboard OCR triggered `102–103` spurious edits across the `20` `no_slide` lectures. Across the 40 OCW clips, un-gated patching raised Mean WER by `+0.82 pp` for `S4-base` (`6.76% → 7.58%`) and `+0.87 pp` for `S4-tiny` (`7.49% → 8.36%`).

---

## Final Engineering Conclusion & Handover Action

We stop the ASR exploration at **`S4-base` (`base.en` + 480p `PP-OCRv6_small` post-ASR correction)**, backed by **50 real technical lecture segments (`253.01 min` / `4.22 hours`)** in addition to the Week 04–07 Earnings-21, ACL-6060, TED-LIUM, and SlideASR-Bench evaluations (`asr_benchmark.test_benchmark_helpers`: **8/8** unit tests passing):
- **Engine & Model:** `faster-whisper` **`base.en`** (`CPU int8`, `beam_size=1`, `vad_filter=True`, `language="en"`).
- **OCR Assistance:** **480p `PP-OCRv6_small` (`fast_text`)** with `dHash64` reuse + **post-ASR phonetic/edit-distance correction** (`PhoneticOCRCorrector`), avoiding Whisper `hotwords` due to their `2.3×` CPU slowdown.
- **Recommended Production Guardrail (per [`docs/asr_handover.md`](./asr_handover.md) and Phase 4C findings):** Keep the raw `SpeechSegment` / `WordToken` transcript intact (`6.45%` raw WER across 50 videos) and store `S4-base` OCR patches as **additive, strictly confidence-gated (`prob < 0.80`) aliases/normalized terms** in the search index, capturing low-confidence technical term fixes without introducing high-confidence false substitutions into clean prose or noisy chalkboard runs. *(Note: in [`asr_benchmark/asr_pipeline.py`](../asr_benchmark/asr_pipeline.py), `PhoneticOCRCorrector` keeps `high_prob_cutoff=0.88` for benchmark reproducibility; on `main`, `backend/app/pipeline/ingestion/asr.py` recently moved from `small` to `distil-small.en`, while `orchestrator.py` still lacks confidence-gated `search_aliases`—see [`docs/asr_handover.md`](./asr_handover.md) §4.3 for the full convergence checklist.)*

---

– Antigravity. Gemini 4, Google, Antigravity IDE, accessed 21:43 on December 01, 2026, prompt: “Read and complete the ASR development process... Put it into a report and preferably a graph to compare those results to validate our choice on each phase... Where's the final test on the 40 more to conclude our choice?”, used to synthesize Phases 1–4 across repository branches and external logs (`D:\Blank\ASR\s4_40video_ocw`), generate standalone phase comparison figures (`docs/assets/asr_phase*.png`), and compile this report; all reported metrics, artifacts, and architectural conclusions were verified by direct file and JSON inspection.
