# AI Usage Declaration — Trần Đăng Khoa (25125056)

**Course:** CS252 — Prompt-Guided Navigation in Lecture Videos  
**Member:** Trần Đăng Khoa (`25125056`, GitHub: `trankhoa8581`)  
**Role:** Backend Developer (Ingestion Pipeline & CPU Performance Optimization)  
**Repository:** `https://github.com/callmelucian/cs252-final-project`  
**Demo Video (Feature #3):** https://youtu.be/Iq9fwuRbXI4  
**Governance Policy:** `AGENT.md` (Section 2) & `docs/team-contract.md` ("Academic integrity and AI use")

---

## 1. Summary

| | |
|---|---|
| **AI tools and models** | **Antigravity IDE** (Google DeepMind): **Gemini 4 Hydrogen** (`gemini-4-hydrogen-high`), **2 sessions** (10 logged milestones), **1 – 12 December 2026** (Weeks 08 and 10). No other AI tool was used for the project. |
| **Purposes** | 1. **CPU Segmenter & OCR Optimization (Week 08):** Auditing M1 Segmenter and M3 OCR bottlenecks and missing table-text retrieval; designing and implementing a 100% CPU-only speedup plan (`FastVisualSegmenter`, `PP-OCRv6_tiny` + `OCR_MAX_SIDE=1280`, incremental diff OCR, global OCR reuse, concurrency limit, CPU profiler); diagnosing and fixing accuracy regressions (`PP-DocLayout-S/-M` missed body text, empty table boxes, dropped inline formulas); benchmarking against 100 OmniDocBench images (`ppstructurev3_fast_cpu`) and real lecture video.<br>2. **Endterm Demo Audit & Recording Setup (Week 10):** Reviewing final demo requirements against the React/FastAPI codebase, preparing local Backend/Frontend/SQLite environments and synthetic test lectures for OCR/ASR and Feature #3 (Multimodal Prompt-Guided Search & Ranking), and validating end-to-end query flows before recording the demo video. |
| **Reasons for using AI** | Rapidly profiling and diagnosing multi-stage ML ingestion bottlenecks (`PP-StructureV3`, `PySceneDetect`, `ffmpeg`/PyAV) on a CPU-only laptop; running controlled ablations (`RapidOCR` vs. `PP-OCRv6_tiny`, `PP-DocLayout-S/-M/-L`, `table_recognition` vs. `overall_ocr_res` harvesting) with regression tests; verifying UI–API–SQLite end-to-end demo checklists against the live codebase. |
| **Human oversight & verification** | I set all engineering constraints (100% CPU-only execution, preserving or improving OCR accuracy while optimizing speed, prioritizing timestamp retrieval over strict HTML table layout), rejected intermediate fast configurations (`PP-DocLayout-S`/`M`) when benchmarks showed `BoW F1` drops (`84.1% -> 72.2%` on `video480`), verified real-video profiling (`my_lecture.mp4`), reviewed and approved atomic Git commits on `feat/cpu-segmenter-ocr-speedup`, and personally tested the live web UI and recorded the Feature #3 demo video in my own voice. |

### Other project contributions (non-Antigravity / earlier weeks)

In addition to the Antigravity-assisted work in Weeks 08 and 10, my repository contributions include:
- **Weeks 01–02:** Updating member roles in `docs/team-contract.md` (`1c3d18e`), authoring `docs/week-02/submission/task_distribution.md` (`8852a70`), and writing Sections 4.2 and 5.2–5.3 of the Week 02 topic-selection report.
- **Week 04:** Prototyping an alternative dual-trigger segmenter (visual pHash diff + ASR pauses), ingestion pipeline scaffold, and ASR/OCR wrappers on branch `origin/tdkhoa` (documented in `docs/week06-mvp-presentation/context-brief.md`).

---

## 2. Measured Results from Week 08 Optimization

- **M1 Visual Segmenter (`FastVisualSegmenter`, `my_lecture.mp4`):** `1149.46` video-FPS (`6.03 s` for a 230.97 s video, `38.32x` realtime), up from `~2 FPS` / `61–74 s` baseline.
- **M3 OCR (100-image OmniDocBench `clean` + `video480`, CPU 5 threads):**
  - Speed (`p50`): `21.81 s -> 7.16 s` (`3.05x` faster on `clean`), `16.36 s -> 6.30 s` (`2.60x` faster on `video480`); `p95` halved (`30.16 s -> 14.70 s` on `video480`).
  - Real lecture video (`my_lecture.mp4`, 7 slides): `p50 = 4.01 s/slide` (`0.261` slide-FPS, `p95 = 4.67 s`).
  - Peak RAM: `2811 MB -> 2064 MB` (`~747 MB` / `26.6%` reduction).
  - Accuracy: `BoW F1` preserved on `clean` (`85.6%`) and improved on `video480` (`84.1% -> 85.0%`); `CER` preserved (`0.24` / `0.23`); `Formula sim` `65.0%` vs. `65.5%` on `clean` and `58.8%` vs. `60.1%` on `video480`.
- **Automated Tests:** `281 passed` in `pytest` after final OCR accuracy fixes.

---

## 3. Log Inventory

| Week | File | Dates | Entries | Tool / Model | Primary Focus |
|---|---|---|---|---|---|
| 08 | [week-08.md](week-08.md) | Dec 01, 2026 | 6 | Antigravity IDE (Gemini 4 Hydrogen) | CPU Segmenter & OCR optimization, accuracy recovery, 100-image benchmark & profiler |
| 10 | [week-10.md](week-10.md) | Dec 10 – Dec 12, 2026 | 4 | Antigravity IDE (Gemini 4 Hydrogen) | Endterm demo audit, OCR/ASR & Feature #3 live setup and verification |
| **Total** | **2 files** | **Dec 01 – Dec 12, 2026** | **10** | | |
