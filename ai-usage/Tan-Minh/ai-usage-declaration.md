# AI Usage Declaration — Nguyễn Tấn Minh (25125027)

**Role:** Team Leader & OCR / Integration Lead  
**Course:** CS252 — Prompt-Guided Navigation in Lecture Videos

## 1. Summary

| | |
|---|---|
| **AI tools and models** | **Claude Code** (Anthropic): Claude Opus 5.5 in the Claude desktop app (Code tab, 39 entries) and in claude.ai/code cloud sessions (10 entries); Claude Sonnet 5.5 in the Claude desktop app (3 entries).<br>**Google Antigravity**: Claude Opus 4.6 (Thinking) (1 entry).<br>**Total:** 53 logged entries, 19 October – 12 December 2026. |
| **Purposes** | 1. **Topic selection (Week 02):** drafting `docs/topic-selection-report.md` and the Beamer deck `docs/slides/topic-selection-slides.tex` from the team draft and the rubric, and comparing four teammate drafts against the report.<br>2. **OCR research and benchmark (Week 04):** comparing OCR models for CPU lecture-slide inference (`src/ocr/technical-specification.md`), planning the benchmark (`src/ocr/benchmark-plan.md`), implementing `src/ocr/benchmark/` on OmniDocBench with video-like degradation, and re-planning model choice for a CPU online track and a Kaggle offline track (`src/ocr/model-selection-plan.md`, Kaggle notebook and local dry-run harness).<br>3. **Image embedding plan (Week 04):** researching multimodal embedding candidates (`src/image-embedding/model-selection-plan.md`).<br>4. **OCR resolution experiment (Week 05):** testing PP-StructureV3 at five input resolutions (1500p to 240p) for accuracy and speed (`make_resolution_variants.py`, `resolution-experiment-report.md`).<br>5. **Demo-critical fixes (Week 06):** fixing out-of-domain gate leaks, the verifier fallback, stale 384-d indices, mock search results and failed deletes before the 21/11 demo (PR #3 into `initial-system`).<br>6. **Planning and coordination (Weeks 03–06):** the team work-schedule artifact, branch status reports, merging the team's branches into `main`, and the module status report.<br>7. **Presentations and report (Weeks 05–09):** Week 05 and Week 06 MVP slides, the final report revision, and the final presentation through several review rounds.<br>8. **Pipeline fixes and features through Claude Code cloud sessions (Weeks 06–09):** concurrent-indexing fix and pipeline quick wins, two full code audits and their fixes, progressive stage-by-stage indexing with live progress and hardware effort levels, folder management and real settings, chart_processor integration, global OCR reuse, and syncing the report with the slides. These sessions authored the 95 `Claude` commits in the Git commit log.<br>9. **Speed and new features (Weeks 08–09):** integrating Trần Đăng Khoa's CPU OCR/segmenter speed-up with faster ASR, frontend typography, the study-notebooks feature, and the Gemini / Claude Haiku / None model setting.<br>10. **Final submission (Week 09):** the task schedule, the combined AI usage file and the Git commit log draft. |
| **Reasons for using AI** | Surveying many OCR and embedding models and their documentation quickly; writing benchmark, evaluation and notebook code that had to run on CPU, Colab and Kaggle; drafting reports and slides from team material; fixing several cross-cutting backend and frontend defects under a demo deadline with regression tests; running long audit-and-fix tasks in cloud sessions while working on other parts of the project. |
| **Human oversight** | I set the scope and constraints of each session (the H2 structure of the topic report, the AI role and data scope, the CPU and 1 GB memory limits, the online and offline tracks, the list of defects and their fixes), chose what to adopt from AI suggestions (for example only the first of eight points from two teammate drafts), made the final model choices, and reviewed generated reports, code and the compiled slides. Each entry records what was verified. |

## 2. Log inventory

| Week | File | Dates | Entries | Tools / models |
|---|---|---|---|---|
| 02 | [week-02.md](week-02.md) | 19 Oct 2026 | 6 | Claude Code, Claude Opus 5.5 |
| 03 | [week-03.md](week-03.md) | 26 Oct 2026 | 1 | Claude Code, Claude Opus 5.5 |
| 04 | [week-04.md](week-04.md) | 3–7 Nov 2026 | 10 | Claude Code, Claude Opus 5.5 |
| 05 | [week-05.md](week-05.md) | 10–11 Nov 2026 | 5 | Google Antigravity, Claude Opus 4.6 (Thinking); Claude Code, Claude Opus 5.5 |
| 06 | [week-06.md](week-06.md) | 17–21 Nov 2026 | 8 | Claude Code (desktop and cloud), Claude Opus 5.5; Claude Sonnet 5.5 |
| 07 | [week-07.md](week-07.md) | 25–28 Nov 2026 | 3 | Claude Code (cloud), Claude Opus 5.5 |
| 08 | [week-08.md](week-08.md) | 30 Nov – 2 Dec 2026 | 13 | Claude Code (desktop and cloud), Claude Opus 5.5; Claude Sonnet 5.5 |
| 09 | [week-09.md](week-09.md) | 9–12 Dec 2026 | 7 | Claude Code (desktop and cloud), Claude Opus 5.5 |
| **Total** | **8 files** | **19 Oct – 12 Dec 2026** | **53** | |

Weeks are calendar weeks starting on Monday (Week 03 = 26 Oct – 1 Nov 2026). Entries for Weeks 03–09 that were not in the earlier shared logs were drafted on 12 Dec 2026 from the Claude Code session transcripts stored on the student's machine and from the cloud sessions' final reports; the cloud sessions' prompts are restated from the session where the exact wording was not available. Lab-assignment sessions that are not about the project are not included.
