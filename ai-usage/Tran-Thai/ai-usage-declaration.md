# AI Usage Declaration — Lý Trần Thái (25125048)

**Course:** CS252 — Prompt-Guided Navigation in Lecture Videos  
**Member:** Lý Trần Thái (`25125048`, GitHub: `LyTranThai`)  
**Role:** Developer (ASR / Speech-to-Text & Chart/Graph Processor Modules)  
**Repository:** `https://github.com/callmelucian/cs252-final-project`  
**Governance Policy:** `AGENT.md` (Section 2) & `docs/team-contract.md` ("Academic integrity and AI use")

---

## 1. Tools & Scope of Use

Throughout Weeks 05–10, I used **Antigravity IDE** (Google DeepMind — Gemini 2.5, Gemini 3.8 Flash, and Gemini 4 Hydrogen) across **93 logged sessions** to support design, implementation, benchmarking, documentation, and demo environment setup for my two core modules:

- **Automatic Speech Recognition (`lecture_stt` & `asr_benchmark`):**
  - Designed and implemented the standalone `lecture_stt` OOP CLI package (`feature/stt-pipeline` / `Reasearh_on_ASR`), including `MediaValidator`, `FFmpegAudioExtractor`, `FasterWhisperEngine`, `MockASREngine`, and multi-format exporters (`.txt`, `.srt`, `.json`).
  - Diagnosed environment and pipeline issues (Python 3.14 wheel incompatibility, Windows Registry vs. process `PATH` resolution, Silero VAD word truncation solved with `--no-vad`, and `--gpu-cap` throughput tuning).
  - Benchmarked CPU vs. GPU scaling and English-only models (`base.en`, `small.en`) on `asr-leaderboard-longform`, then evaluated OCR-assisted CPU ASR strategies (`S1`–`S5`, porting `PPOCRv6`/`PPStructureV3` 480p OCR into `asr_benchmark/ocr_helper.py`) across `acl-6060`, `TED-LIUM v3`, `SlideASR-Bench`, and 40 MIT OCW video segments.
- **Chart / Graph Processor (`chart_processor`):**
  - Researched and authored `adr/001_chart_graph_processing_and_occlusion_handling.md` and implemented the modular detection, bounding/occlusion-handling, and extraction pipeline on `Chart/Graph-Processor`.
  - Optimized CPU throughput with a 2-second interval + two-stage scene-gate strategy, audited animation/diagram false positives across 8 lecture videos, and tested standalone native chart extraction.
- **Documentation, Handover & Demo Preparation:**
  - Refined Week 05 Computational Thinking report and Beamer slides (`docs/Week05/`).
  - Authored `docs/asr_development_report.md`, `docs/asr_handover.md`, `docs/chart_development_report.md`, `docs/chart_handover.md`, and `docs/demo_recording_script.md` with supporting benchmark plots.
  - Set up isolated git worktrees (`Final_Project`, `Final_Project_asr`, `Final_Project_main`), Python virtual environments, Docker Desktop + WSL2 backend/frontend containers, and Gemini API verifier configuration.

---

## 2. Human Oversight & Verification

- **Architecture & Requirement Decisions:** I specified module boundaries, CLI parameters (`--gpu-cap`, `--no-vad`, `--scene-gate`, `--extract`, `--debug`), standalone vs. `main`-branch integration boundaries, and CPU-only runtime constraints.
- **Empirical Validation & Ground-Truth Review:** I supplied test audio/video samples (`Test_Sample`, `4320211.wav`, MIT OCW and YouTube lecture clips), manually inspected `yes/` and `no/` frame output folders to classify valid vs. false-positive chart detections, rejected overfitting fine-tuned heads, and directed benchmark loop ordering and sample counts.
- **Test & Build Verification:** Automated unit tests (`42` / `41` passed in `chart_processor/tests`, `8/8` passed in `asr_benchmark.test_benchmark_helpers`, `17/17` passed in `lecture_stt` tests), document link checks, and live Docker `/api/v1/health` and `/api/v1/system/info` checks were verified on disk before handovers.

---

## 3. Log Inventory

| Log File | Dates Covered | Entries | Primary Focus |
| :--- | :--- | :---: | :--- |
| [week-05.md](week-05.md) | Nov 10 – Nov 11, 2026 | 24 | Week 05 CT report & slides, `lecture_stt` standalone CLI, initial HF benchmarks |
| [week-06.md](week-06.md) | Nov 20 – Nov 21, 2026 | 15 | `--no-vad` & GPU cap tuning, `chart_processor` ADR, implementation & visual tests, `main` Docker check |
| [week-07.md](week-07.md) | Nov 27, 2026 | 14 | `asr-leaderboard-longform` CPU/GPU benchmarks, `.en` models, word-level S/D/I evaluation |
| [week-08.md](week-08.md) | Dec 01 – Dec 04, 2026 | 27 | Two-stage CPU `chart_processor` & FP audit, OCR-assisted CPU ASR (`S1`–`S5`, 40-video OCW), handover reports |
| [week-10.md](week-10.md) | Dec 10 – Dec 12, 2026 | 13 | Endterm demo checklist & script, multi-worktree/venv setup, Docker/WSL2 & Gemini API setup |
| **Total** | **Weeks 05–10** | **93** | |
