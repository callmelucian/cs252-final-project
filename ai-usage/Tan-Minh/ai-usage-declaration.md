# AI Usage Declaration — Nguyễn Tấn Minh (25125027)

**Role:** Team Leader & OCR / Integration Lead  
**Course:** CS252 — Prompt-Guided Navigation in Lecture Videos

## 1. Summary

| | |
|---|---|
| **AI tools and models** | **Claude Code** (Anthropic): Claude Opus 5.5 in the Claude desktop app (Code tab, 12 sessions) and in a claude.ai/code cloud session (1 session); Claude Sonnet 5.5 in the Claude desktop app (1 session).<br>**Google Antigravity**: Claude Opus 4.6 (Thinking) (1 session).<br>**Total:** 15 logged sessions, 19 October – 2 December 2026. |
| **Purposes** | 1. **Topic selection (Week 02):** drafting `docs/topic-selection-report.md` and the Beamer deck `docs/slides/topic-selection-slides.tex` from the team draft and the rubric, and comparing four teammate drafts against the report.<br>2. **OCR research and benchmark (Week 04):** comparing OCR models for CPU lecture-slide inference (`src/ocr/technical-specification.md`), planning the benchmark (`src/ocr/benchmark-plan.md`), implementing `src/ocr/benchmark/` on OmniDocBench with video-like degradation, and re-planning model choice for a CPU online track and a Kaggle offline track (`src/ocr/model-selection-plan.md`, Kaggle notebook and local dry-run harness).<br>3. **Image embedding plan (Week 04):** researching multimodal embedding candidates (`src/image-embedding/model-selection-plan.md`).<br>4. **OCR resolution experiment (Week 05):** testing PP-StructureV3 at five input resolutions (1500p to 240p) for accuracy and speed (`make_resolution_variants.py`, `resolution-experiment-report.md`).<br>5. **Demo-critical fixes (Week 07):** fixing out-of-domain gate leaks, the verifier fallback, stale 384-d indices, mock search results and failed deletes before the 21/11 demo (PR #3 into `initial-system`).<br>6. **Model settings and study notes (Week 09):** porting the Gemini / Claude Haiku / None setting to the main checkout and adding Claude study notes. |
| **Reasons for using AI** | Surveying many OCR and embedding models and their documentation quickly; writing benchmark, evaluation and notebook code that had to run on CPU, Colab and Kaggle; drafting reports and slides from team material; fixing several cross-cutting backend and frontend defects under a demo deadline with regression tests. |
| **Human oversight** | I set the scope and constraints of each session (the H2 structure of the topic report, the AI role and data scope, the CPU and 1 GB memory limits, the online and offline tracks, the list of defects and their fixes), chose what to adopt from AI suggestions (for example only the first of eight points from two teammate drafts), made the final model choices, and reviewed generated reports, code and the compiled slides. Each entry records what was verified. |

## 2. Log inventory

| Week | File | Dates | Sessions | Tools / models |
|---|---|---|---|---|
| 02 | [week-02.md](week-02.md) | 19 Oct 2026 | 6 | Claude Code, Claude Opus 5.5 |
| 04 | [week-04.md](week-04.md) | 3–6 Nov 2026 | 6 | Claude Code, Claude Opus 5.5 |
| 05 | [week-05.md](week-05.md) | 10 Nov 2026 | 1 | Google Antigravity, Claude Opus 4.6 (Thinking) |
| 07 | [week-07.md](week-07.md) | 20 Nov 2026 | 1 | Claude Code (cloud session), Claude Opus 5.5 |
| 09 | [week-09.md](week-09.md) | 2 Dec 2026 | 1 | Claude Code, Claude Sonnet 5.5 |
| **Total** | **5 files** | **19 Oct – 2 Dec 2026** | **15** | |
