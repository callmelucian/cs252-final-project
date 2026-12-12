# Trần Đăng Khoa (25125056, GitHub `trankhoa8581`)

Backend Developer — Ingestion Pipeline & CPU Performance Optimization.

| File | Content |
|---|---|
| [AI usage declaration](ai-usage-declaration.md) | Tools, project contributions, scope of AI assistance, human oversight, and log inventory |
| [Week 08](week-08.md) | CPU Segmenter (`FastVisualSegmenter`) & OCR (`PP-StructureV3`) optimization, table/formula accuracy recovery, and 100-image OmniDocBench benchmark (6 entries) |
| [Week 10](week-10.md) | Final demo checklist audit, OCR/ASR & Feature #3 end-to-end demo environment setup, and live verification (4 entries) |
| [Demo video link](video-demo.md) | Feature #3 demo video URL |

## Demo video

| Feature | Link |
|---|---|
| 3. Multimodal Prompt-Guided Search & Ranking | https://youtu.be/Iq9fwuRbXI4 |

## Project contributions & where the work lives

All contributions by Trần Đăng Khoa (`25125056`, `trankhoa8581`) across the semester:

- **Weeks 01–02 (`main`, non-AI / team collaboration):**
  - Updated team roles in [`docs/team-contract.md`](../../docs/team-contract.md) (`1c3d18e`).
  - Authored [`docs/week-02/submission/task_distribution.md`](../../docs/week-02/submission/task_distribution.md) (`8852a70`) and contributed Sections 4.2 (LLM query understanding & validation rules) and 5.2–5.3 (technical feasibility & evaluation) of the Week 02 topic-selection report.
- **Week 04 (`origin/tdkhoa`, unmerged prototype):**
  - Built an alternative dual-trigger segmenter prototype (visual pHash diff + ASR pauses), ingestion pipeline scaffold, and ASR/OCR engine wrappers (documented in [`docs/week06-mvp-presentation/context-brief.md`](../../docs/week06-mvp-presentation/context-brief.md); superseded when the team adopted `ndhuy`'s segmenter).
- **Week 08 (`feat/cpu-segmenter-ocr-speedup`, merged to `main` in `610ee63`):**
  - **M1 Segmenter (`FastVisualSegmenter`):** Added 1-pass low-res `ffmpeg` pipe + 4×4 spatial grid MAD + single-open PyAV batch keyframe extraction in [`backend/app/pipeline/ingestion/segmenter.py`](../../backend/app/pipeline/ingestion/segmenter.py) (`5a7d670` / `bbcb2fd`), reaching `1149.46` video-FPS (`38.32x` realtime) on CPU.
  - **M3 OCR (`PPStructureV3OCREngine`):** Optimized CPU OCR via `PP-OCRv6_tiny` recognition, `OCR_MAX_SIDE=1280` in-memory downscale, incremental slide diff OCR, V3 JSON parser fixes, `PP-DocLayout_plus-L` layout retention, zero-cost table text harvesting from `overall_ocr_res`, and inline `$...$` formula extraction in [`backend/app/pipeline/ingestion/ocr.py`](../../backend/app/pipeline/ingestion/ocr.py) (`31f0955` / `cc4d36d`, `0086195` / `200d424`).
  - **Pipeline, Profiling & Benchmarks:** Added global OCR reuse and CPU concurrency gate in [`backend/app/pipeline/orchestrator.py`](../../backend/app/pipeline/orchestrator.py) (`2fc4168`), CPU profiler [`backend/scripts/profile_ingestion.py`](../../backend/scripts/profile_ingestion.py) (`3da7d46` / `dd54d40`), unit tests (`281 passed`), and 100-image OmniDocBench benchmark results in [`src/ocr/benchmark/results/report.md`](../../src/ocr/benchmark/results/report.md) (`1633783` / `5cc0658`).
- **Week 10 (Demo & Verification):**
  - Audited the endterm demo checklist against the codebase, prepared and verified the local Backend + Frontend + SQLite environment for Feature #3 (Multimodal Prompt-Guided Search & Ranking), and recorded the end-to-end demo video: https://youtu.be/Iq9fwuRbXI4.
