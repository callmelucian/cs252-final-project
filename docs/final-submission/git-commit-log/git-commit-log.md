# Git Commit Log — CS252 Group 05

Generated 2026-12-12 14:42 from the GitHub repository `callmelucian/cs252-final-project`.

**Branches scanned (2):**

1. `final-submission-items`
2. `main`

**Counting rules:**

- Each commit is counted **once**, even if it is on several branches.
- **Commits** = non-merge commits. Merge commits are counted in a separate column.
- **Lines** = lines added / deleted in non-merge commits. Binary and generated files are excluded: PDF, Office files, images, video, JSON, CSV, notebooks, model weights.
- **Branch** = `main` if the commit is on `main`; otherwise one feature branch that contains it.

## Section 0 — Summary

| # | Student ID | Full name | Git username(s) | Commits | Merges | Lines +/− | Share of commits | Contribution % | Demo video (feature) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 25125027 | Nguyễn Tấn Minh | `callmelucian`, `Claude` (Claude Code) | 156 (61 own + 95 Claude Code) | 36 | +40,669 / −10,701 | 54.4 % | **25 %** | Study Notebooks & AI Study Notes Generation: https://youtu.be/PWYte0NFE5k |
| 2 | 25125084 | Trần Gia Huy | `FubuGold` | 60 | 7 | +22,960 / −4,065 | 20.9 % | **27 %** | User AuthN and Account Management: https://youtu.be/2sMBQ8-661o |
| 3 | 25125050 | Bùi Đỗ Thiên Ân | `GasmaskChan`, `Gasmask-Chan`, `An Thien Bui-Do` | 25 | 4 | +7,960 / −3,003 | 8.7 % | **13 %** | Feature 4: Interactive YouTube-Style Video Preview & Timeline Navigation: https://youtu.be/isJYgm5Ij1k |
| 4 | 25125014 | Nguyễn Đức Huy | `SpheraXX` | 20 | 1 | +5,830 / −209 | 7.0 % | **11 %** | Corpus (Folder) Management & Video Organization: https://youtu.be/3OCgkqHsfko |
| 5 | 25125048 | Lý Trần Thái | `LyTranThai`, `Lý Trần Thái` | 9 | 0 | +15,690 / −539 | 3.1 % | **11 %** | Search Preference Settings and Diagnostics: https://youtu.be/cmSktODRuuc |
| 6 | 25125056 | Trần Đăng Khoa | `trankhoa8581` | 14 | 1 | +3,597 / −412 | 4.9 % | **8 %** | Multimodal Prompt-Guided Search & Ranking: https://youtu.be/Iq9fwuRbXI4 |
| 7 | 23125054 | Ngô Tấn Đạt | `TanDat`, `diamondzone1` | 3 | 1 | +1,374 / −24 | 1.0 % | **5 %** | Video Upload, Progressive Indexing & Video Lifecycle: https://youtu.be/YwnoakKW_vM |
| | | **Total** | | **287** | | | **100 %** | **100 %** | |

**Contribution %** was agreed by the team (total 100 %). *Share of commits* is shown only for reference. Commits authored by `Claude` were made by Claude Code sessions run by Nguyễn Tấn Minh and count for Tấn Minh; Tấn Minh's *Lines* include them.

### Reasoning (where % and commit count differ)

- **Nguyễn Tấn Minh: about 54 % of commits, 25 %.** 95 of Tấn Minh's commits were made by Claude Code sessions Tấn Minh ran (code audits and fixes done by an AI agent and reviewed by Tấn Minh; logged in Tấn Minh's AI usage file, weeks 06–09), and the merge commits (counted separately) are integration work. Many of the other commits are documents and slides. The share is set below Gia Huy's because Gia Huy designed and built most of the system these fixes apply to.
- **Trần Gia Huy: about 21 % of commits, 27 % (highest).** System architect: designed and built the backend, the 10-stage pipeline, storage and search, SigLIP 2, Docker, authentication, and most tests. Most of the running system is Gia Huy's work. 1 of the 60 commits repeats an earlier one (same `git patch-id`: `8e35b11` = `593a5f2`).
- **Bùi Đỗ Thiên Ân: about 9 % of commits, 13 %.** The Figma design work happened outside Git, and the frontend commits are large and grouped (+7,960 lines).
- **Nguyễn Đức Huy: about 7 % of commits, 11 %.** Segmentation threshold study (F1 0.91), OCR/segmenter profiling, the Local Hugging Face verifier, the final-slide review and speaking script, and the commit-log generator. The Week 04–05 work was on the `ndhuy` branch, which was deleted and later restored and merged.
- **Lý Trần Thái: about 3 % of commits, 11 %.** Few commits but large ones (+15,690 lines, about 1,743 per commit): two whole modules (the `lecture_stt` ASR package with its benchmarks, and the chart processor) were built on separate branches and committed in batches. The research and handover reports for both are also Trần Thái's work.
- **Trần Đăng Khoa: about 5 % of commits, 8 %.** 5 of Đăng Khoa's commits repeat an earlier commit (same `git patch-id`: `dd54d40` = `3da7d46`, `cc4d36d` = `31f0955`, `bbcb2fd` = `5a7d670`, `5cc0658` = `1633783`, `200d424` = `0086195`), so they count the same work twice. Raised for work that is not in Git: collecting the video corpus and writing pilot and benchmark queries (Team B), plus the CPU OCR/segmenter speed-up.
- **Ngô Tấn Đạt: about 1 % of commits, 5 %.** The Lecture outline feature was committed as one commit (`8c9c132`). Raised for work that is not in Git: the Team B video corpus and queries, and pipeline checks on real videos (Tấn Đạt's AI usage log, weeks 08–10).
- **Deleted branches:** every feature branch was merged into `main` before it was deleted on GitHub, so all commits are on `main` and counted. The `Branch` column therefore shows `main` for every commit.

### Main tasks

- **Nguyễn Tấn Minh:** Team leader; Week 2–6 proposals and slides; OCR research, OmniDocBench benchmark and Kaggle GPU notebook; OCR resolution experiment; demo-critical fixes and Gemini verifier for the MVP demo; code audits and fixes, progressive indexing (Claude Code sessions); integrating the CPU speed-up and faster ASR; final report, slides and submission.
- **Trần Gia Huy:** System design and backend: FastAPI, SQLite/FAISS/BM25, 10-stage orchestrator, OCR/ASR/segmenter integration, SigLIP 2, Docker CUDA, ADRs, pytest suite; Figma UI wiring; authentication and user management; final report draft.
- **Bùi Đỗ Thiên Ân:** Frontend: Figma UI, React + Vite, frontend–backend wiring, byte-range streaming, YouTube-style video preview, speed-drag UX, offline fallback, sidebar and storage quota; final slides fixes.
- **Nguyễn Đức Huy:** H04 slide-pipeline CLI and LPM trial; data-format spec; segmenter F1 sweep (t = 8); revised Week 05 CT deck; OCR/segmenter profiling; Local Hugging Face verifier; final-slide review; commit-log generator.
- **Lý Trần Thái:** ASR research and benchmarks (faster-whisper vs PhoWhisper, English-only models, OCR-assisted ASR); `lecture_stt` CLI; chart processor; ASR and chart handover reports.
- **Trần Đăng Khoa:** Week 02 task distribution and report sections 4.2 and 5.2–5.3; video corpus and queries (Team B); dual-trigger segmentation prototype; ingestion pipeline scaffolding; ASR/OCR wrapper research; CPU OCR/segmenter speed-up.
- **Ngô Tấn Đạt:** Team contract setup; video corpus and queries (Team B); pipeline checks on real videos; Lecture outline (automatic chapters) feature.

## Section 1 — Nguyễn Tấn Minh

156 commits, 36 merges, +40,669 / −10,701 lines.

| Date | Hash | Branch | Author | Message | +/− |
|---|---|---|---|---|---|
| 2026-10-10 14:08 | `a4db5b8` | `main` | callmelucian | Initial commit | +2 / −0 |
| 2026-10-10 14:48 | `73c425f` | `main` | callmelucian | docs: Create AGENT.md | +143 / −0 |
| 2026-10-10 14:50 | `751f645` | `main` | callmelucian | docs: Edit AGENT.md | +1 / −1 |
| 2026-10-10 14:52 | `fcb71e3` | `main` | callmelucian | docs: Edit AGENT.md | +2 / −2 |
| 2026-10-11 22:18 | `937d0eb` | `main` | callmelucian | docs: Create team contract (Week 01 report) | +33 / −0 |
| 2026-10-16 16:29 | `7ecfb9e` | `main` | callmelucian | docs: Update team contract | +44 / −33 |
| 2026-10-16 21:46 | `e74eac2` | `main` | callmelucian | docs(team-contract): Add front-end developer role for Đức Huy | +1 / −0 |
| 2026-10-16 21:52 | `43b359a` | `main` | callmelucian | docs(team-contract): Fill in team information | +15 / −0 |
| 2026-10-16 22:03 | `79f1d8c` | `main` | callmelucian | docs: Minor changes | +3 / −1 |
| 2026-10-16 22:04 | `1a1abae` | `main` | callmelucian | docs: Minor changes | +1 / −1 |
| 2026-10-19 23:13 | `51eb5af` | `main` | callmelucian | Merge branch 'main' of https://github.com/callmelucian/cs252-final-project *(merge)* | +0 / −0 |
| 2026-10-19 23:13 | `896edca` | `main` | callmelucian | docs: Topic selection report | +1004 / −0 |
| 2026-10-19 23:20 | `82df5da` | `main` | callmelucian | docs: Finalize week 02 submission | +404 / −3699 |
| 2026-10-19 23:29 | `35eb3a1` | `main` | callmelucian | docs: Minor changes | +1 / −1 |
| 2026-10-21 13:16 | `4f4603c` | `main` | callmelucian | docs: Finalize slides | +2006 / −91 |
| 2026-10-21 14:13 | `8d81889` | `main` | callmelucian | Finalize slide | +348 / −162 |
| 2026-10-21 15:07 | `56f84a5` | `main` | callmelucian | Finalize slide (2) | +19 / −18 |
| 2026-10-21 15:24 | `4a415ad` | `main` | callmelucian | Finalize slides (3) | +52 / −53 |
| 2026-10-21 15:41 | `467268d` | `main` | callmelucian | Finalize slide (4) | +10 / −11 |
| 2026-11-03 16:06 | `b81be66` | `main` | callmelucian | docs: Initial planning for OCR modules | +188 / −0 |
| 2026-11-04 09:59 | `aacd755` | `main` | callmelucian | docs: Rename AI usage file to avoid conflicts | +0 / −0 |
| 2026-11-04 09:59 | `850ddd4` | `main` | callmelucian | feat: Implement OCR runner and benchmarks | +741 / −91 |
| 2026-11-04 10:11 | `7ab3f0b` | `main` | callmelucian | fix: Clone private repo in Kaggle notebook via GITHUB_TOKEN secret | +1 / −1 |
| 2026-11-04 17:19 | `7d00dd4` | `main` | callmelucian | fix: Restore torch's NCCL after installing paddlepaddle-gpu on Kaggle | +1 / −1 |
| 2026-11-04 17:23 | `da81c21` | `main` | callmelucian | fix: Harden Kaggle GPU setup against torch/NCCL clash | +0 / −0 |
| 2026-11-04 23:32 | `624928f` | `main` | callmelucian | fix: Run Paddle in an isolated venv on Kaggle | +2 / −0 |
| 2026-11-06 21:15 | `712e474` | `main` | callmelucian | feat: Paddle-free Kaggle bake-off for PaddleOCR-VL-1.6 and SenOCR-Vi | +729 / −11 |
| 2026-11-06 22:00 | `cff2afd` | `main` | callmelucian | feat: Add online-track OCR demo script for images, folders and videos | +131 / −0 |
| 2026-11-10 20:19 | `9672fdc` | `main` | callmelucian | feat(benchmark): Run parameter fine-tune experiment for in-class report | +203 / −9 |
| 2026-11-11 13:40 | `ee7b87c` | `main` | callmelucian | docs: Add new presentation slides | +1056 / −1515 |
| 2026-11-17 21:22 | `07c6ef8` | `main` | callmelucian | Update W05 presentation resources | +14 / −9 |
| 2026-11-19 00:00 | `bdcdac6` | `main` | callmelucian | docs: Pre-presentation submission | +1684 / −0 |
| 2026-11-20 10:33 | `c65e865` | `main` | Claude | test(embedder): skip torch-dependent SigLIP2 tests when torch is absent | +4 / −1 |
| 2026-11-20 10:35 | `5bbace5` | `main` | Claude | fix(retrieval): gate out-of-domain queries on content-word matches | +386 / −34 |
| 2026-11-20 10:37 | `ea45bc3` | `main` | Claude | fix(verifier): reject out-of-domain hits in mock and Gemini verifiers | +241 / −88 |
| 2026-11-20 10:38 | `9dc05a4` | `main` | Claude | fix(indexing): detect stale 384-d indices and add re-embedding path | +335 / −13 |
| 2026-11-20 10:39 | `e49bf8e` | `main` | Claude | fix(frontend): only remove a deleted video after the backend confirms | +5 / −2 |
| 2026-11-20 10:39 | `e4a0ec9` | `main` | Claude | fix(frontend): show real search errors instead of mock results | +60 / −21 |
| 2026-11-20 10:40 | `3718469` | `main` | Claude | docs(ai-usage): add week 07 AI usage entry | +3 / −0 |
| 2026-11-20 10:40 | `ca6d99b` | `main` | Claude | feat(retrieval): boost segments whose OCR contains quoted on-screen text | +75 / −3 |
| 2026-11-20 15:40 | `d201662` | `main` | callmelucian | Merge pull request #2 from callmelucian/initial-system *(merge)* | +0 / −0 |
| 2026-11-20 22:55 | `2620dd0` | `main` | callmelucian | chore(config): store PaddleOCR model cache in gitignored backend/cache | +7 / −0 |
| 2026-11-21 00:12 | `9ebc8e8` | `main` | callmelucian | feat(frontend): show a waiting state while a search runs | +102 / −6 |
| 2026-11-21 00:12 | `7930d32` | `main` | callmelucian | fix(verifier): real Gemini verification with batching and model ladder | +701 / −71 |
| 2026-11-21 04:20 | `36422b1` | `main` | Claude | Preload the SigLIP2 embedder when the server starts | +96 / −0 |
| 2026-11-21 04:20 | `3bcc4a3` | `main` | Claude | Fix concurrent ingestion: serialize the shared PP-StructureV3 model | +176 / −0 |
| 2026-11-21 04:22 | `9f763f4` | `main` | Claude | Pause a busy Gemini model for BUSY_COOLDOWN_S after 503/504 | +51 / −3 |
| 2026-11-21 04:22 | `c13af50` | `main` | Claude | Stop ingestion cleanly when its video is deleted mid-run | +196 / −1 |
| 2026-11-21 04:23 | `54351fb` | `main` | Claude | Reuse OCR/figure results for repeated slides | +159 / −4 |
| 2026-11-21 04:25 | `b61db9b` | `main` | Claude | Add search evaluation script and a draft query set | +351 / −0 |
| 2026-11-21 10:41 | `91f9006` | `main` | callmelucian | Merge branch 'fix/gemini-verifier' *(merge)* | +0 / −0 |
| 2026-11-21 10:49 | `dee9af9` | `main` | callmelucian | Merge branch 'feature/w07-integration' *(merge)* | +0 / −0 |
| 2026-11-21 10:49 | `e2878b0` | `main` | callmelucian | Merge branch 'main' into feature/w07-integration *(merge)* | +0 / −0 |
| 2026-11-21 12:57 | `bc4da40` | `main` | callmelucian | feat(search): retry verification on the next ranked candidates | +246 / −16 |
| 2026-11-21 12:58 | `a009710` | `main` | callmelucian | Merge branch 'feature/verifier-retry-rounds' *(merge)* | +0 / −0 |
| 2026-11-21 12:58 | `93c1e55` | `main` | callmelucian | Merge branch 'claude/gallant-newton-begprn' *(merge)* | +0 / −0 |
| 2026-11-21 13:34 | `28bf6b7` | `main` | callmelucian | docs(w06): align MVP slides with the current pipeline | +33 / −40 |
| 2026-11-21 13:34 | `b7c3a7d` | `main` | callmelucian | feat(search): make OCR-extracted LaTeX formulas searchable | +117 / −7 |
| 2026-11-21 13:43 | `6e38c09` | `main` | callmelucian | docs(w06): rewrite slide 7 as a plain problem description | +6 / −8 |
| 2026-11-21 19:29 | `b477303` | `main` | callmelucian | feat(chart_processor): merge Chart/Graph-Processor into main *(merge)* | +0 / −0 |
| 2026-11-25 16:43 | `22147f2` | `main` | Claude | fix(search): search all checked videos via target.type "videos" (H1) | +102 / −27 |
| 2026-11-25 16:44 | `ac79a3e` | `main` | Claude | perf(ingestion): one PP-StructureV3 inference per keyframe (H2) | +52 / −54 |
| 2026-11-25 16:45 | `d6e2045` | `main` | Claude | fix(ingestion): silent slides keep an empty ASR transcript (H3) | +53 / −2 |
| 2026-11-25 16:46 | `4483377` | `main` | Claude | fix(ui): truthful upload/indexing state, tracked job pollers, progress (H5) | +304 / −121 |
| 2026-11-25 16:47 | `bb8e374` | `main` | Claude | fix(ui): preview lists all slide segments; search opens on Matched Moments (H6) | +129 / −118 |
| 2026-11-25 16:48 | `ba173d9` | `main` | Claude | refactor(api): remove /reprocess and basic/deep PreprocessingMode (H4) | +24 / −110 |
| 2026-11-25 16:50 | `43b508e` | `main` | Claude | fix(search): real OCR/ASR attribution; enforce temporal, drop visual_attrs (H7) | +277 / −42 |
| 2026-11-25 16:52 | `e1a9a4e` | `main` | Claude | fix(storage): store media paths relative to their storage dirs (M1) | +209 / −19 |
| 2026-11-25 16:53 | `7edae7a` | `main` | Claude | fix(media): 416 for unsatisfiable ranges, suffix ranges, keyframe confinement (M3) | +85 / −11 |
| 2026-11-25 16:53 | `272a286` | `main` | Claude | fix(upload): validate format and size, stream to disk off the event loop (M2) | +90 / −7 |
| 2026-11-25 16:54 | `c2c7b33` | `main` | Claude | refactor(search): async route awaits the orchestrator directly (M6) | +27 / −33 |
| 2026-11-25 16:56 | `8d00c52` | `main` | Claude | fix(db): deleting a corpus no longer deletes its videos (M5) | +26 / −1 |
| 2026-11-25 16:56 | `7e29eab` | `main` | Claude | fix(ui): load every page of the video list (M4) | +14 / −3 |
| 2026-11-25 16:56 | `299455a` | `main` | Claude | fix(config): env-configurable CORS, gated metadata import, aligned defaults (M7) | +140 / −17 |
| 2026-11-25 16:57 | `4b3b3a5` | `main` | Claude | fix(ui): stop silently rescaling playback to mismatched timelines (L4) | +19 / −5 |
| 2026-11-25 16:57 | `ea8d244` | `main` | Claude | chore(ui): enable strict TypeScript (L3) | +0 / −0 |
| 2026-11-25 16:57 | `5dddd8d` | `main` | Claude | chore(deps): drop unused openai-whisper and easyocr (L2) | +1 / −3 |
| 2026-11-25 16:57 | `3dab9e2` | `main` | Claude | chore(ui): remove unused ChatStream, chat types/data and video.js (L1) | +2 / −282 |
| 2026-11-25 16:58 | `e47877a` | `main` | Claude | docs: rewrite AGENT.md for the Python/React stack; README setup (L4) | +124 / −94 |
| 2026-11-25 17:00 | `f2d2f10` | `main` | Claude | docs: align frontend, keyframe and architecture docs with the code | +171 / −237 |
| 2026-11-25 17:01 | `b1e510c` | `main` | Claude | docs(api): document reindex, metadata endpoints, multi-video target, limits | +177 / −107 |
| 2026-11-25 17:02 | `b64962a` | `main` | Claude | docs(docker): data/cache volumes, GPU reservation and env overrides | +43 / −7 |
| 2026-11-25 17:05 | `2bbab3b` | `main` | Claude | docs(config): list every env var the code reads; relative links | +40 / −18 |
| 2026-11-25 17:05 | `ef8469f` | `main` | Claude | docs(pipeline): fix model drift and document the real retrieval behaviour | +154 / −123 |
| 2026-11-25 23:03 | `83ddbff` | `main` | callmelucian | Merge pull request #5 from callmelucian/feature/chart-processor *(merge)* | +0 / −0 |
| 2026-11-27 11:51 | `925eb2b` | `main` | Claude | docs(plans): user management and preprocessing efficiency plan | +387 / −0 |
| 2026-11-27 11:56 | `d77d149` | `main` | Claude | fix(videos): run the pipeline for reprocess requests | +23 / −2 |
| 2026-11-27 11:56 | `29052cd` | `main` | Claude | fix(media): serve keyframes from the segment's stored keyframe path | +70 / −4 |
| 2026-11-27 11:58 | `e323ed7` | `main` | Claude | docs(plans): add progressive stage-by-stage indexing design | +124 / −1 |
| 2026-11-27 12:55 | `430f7d8` | `main` | Claude | feat(index): publish search indices as atomic versions | +162 / −20 |
| 2026-11-27 12:55 | `d33989b` | `main` | Claude | refactor(embedder): add fuse_components to combine separately encoded vectors | +50 / −4 |
| 2026-11-27 13:00 | `a04dc0a` | `main` | Claude | feat(pipeline): index videos stage by stage, searchable after each stage | +561 / −210 |
| 2026-11-27 13:00 | `5a05ce8` | `main` | Claude | feat(jobs): add per-stage progress model and tracker | +264 / −0 |
| 2026-11-27 13:02 | `384f556` | `main` | Claude | feat(jobs): stream job progress as Server-Sent Events | +66 / −2 |
| 2026-11-27 13:02 | `79a2e53` | `main` | Claude | feat(jobs): expose per-stage progress and index state in the API | +208 / −6 |
| 2026-11-27 13:06 | `1a5062d` | `main` | Claude | feat(search): search videos that are still being indexed | +492 / −24 |
| 2026-11-27 13:11 | `b1dda8a` | `main` | Claude | docs(api): document progressive indexing, stage progress and the SSE stream | +63 / −0 |
| 2026-11-27 13:11 | `d7028c7` | `main` | Claude | feat(frontend): live per-stage indexing progress and search on partial indexes | +505 / −91 |
| 2026-11-27 13:24 | `9a0c999` | `main` | Claude | feat(hardware): let users choose a hardware effort level per job | +520 / −29 |
| 2026-11-27 13:26 | `ebf8b58` | `main` | Claude | docs(hardware): document effort levels and their settings | +31 / −0 |
| 2026-11-27 13:26 | `3944ba7` | `main` | Claude | feat(frontend): choose the hardware effort level for uploads | +179 / −2 |
| 2026-11-28 05:37 | `dff39ff` | `main` | Claude | Merge feature/preprocessing-efficiency into initial-system line *(merge)* | +0 / −0 |
| 2026-11-28 05:39 | `0e570a1` | `main` | Claude | feat(corpora): persist folder rename, delete, merge and video moves | +514 / −68 |
| 2026-11-28 05:42 | `21d3346` | `main` | Claude | feat(settings): replace placeholder settings with real ones | +500 / −157 |
| 2026-11-28 05:44 | `7771866` | `main` | Claude | chore(docker): run on CPU by default, GPU through an override file | +33 / −14 |
| 2026-11-28 05:44 | `09df77d` | `main` | Claude | feat(frontend): reprocess or rebuild the index of a lecture from the sidebar | +361 / −14 |
| 2026-11-28 05:54 | `1e2b243` | `main` | Claude | feat(pipeline): integrate the team chart_processor into the figure stage | +608 / −17 |
| 2026-11-28 05:56 | `57481cc` | `main` | Claude | fix(ui): compact sidebar storage footer; document the chart processor setup | +15 / −3 |
| 2026-11-30 01:17 | `3389b52` | `main` | Claude | fix(videos): schedule the pipeline when a video is reprocessed | +16 / −2 |
| 2026-11-30 01:17 | `c244b39` | `main` | Claude | fix(media): serve keyframes from the segment's stored keyframe_path | +85 / −18 |
| 2026-11-30 01:19 | `141dc78` | `main` | Claude | fix(pipeline): mark the video failed when its ingestion fails | +115 / −5 |
| 2026-11-30 01:20 | `ca748a2` | `main` | Claude | fix(media): follow HTTP range rules when streaming video | +86 / −12 |
| 2026-11-30 01:21 | `c0deb7b` | `main` | Claude | fix(pipeline): leave a silent slide's transcript empty | +41 / −2 |
| 2026-11-30 01:21 | `3571bd9` | `main` | Claude | fix(search): match intent cue words as whole words, quotes as double quotes | +98 / −26 |
| 2026-11-30 01:22 | `84c88b6` | `main` | Claude | fix(metadata): rebuild the search index properly on import | +129 / −19 |
| 2026-11-30 01:25 | `6578af1` | `main` | Claude | fix(deps): put the app's startup imports in requirements-base.txt | +7 / −6 |
| 2026-11-30 01:25 | `c1b44d2` | `main` | Claude | fix(frontend): let large uploads finish and show failed uploads as failed | +14 / −4 |
| 2026-11-30 01:28 | `a2cf8d5` | `main` | Claude | docs: record the two audit issues that need a team decision | +55 / −0 |
| 2026-11-30 01:28 | `18bf1cb` | `main` | Claude | fix(chart_processor): fail instead of returning sample chart data | +93 / −4 |
| 2026-11-30 01:30 | `d54680e` | `main` | Claude | fix(pipeline): resolve videos left "processing" by earlier failures | +32 / −2 |
| 2026-11-30 07:51 | `f9df801` | `main` | Claude | Merge ccr-f17d76f2-8s4miw into the audit-fix branch *(merge)* | +0 / −0 |
| 2026-11-30 08:59 | `2a86604` | `main` | Claude | docs(audit): add follow-up code audit with prioritised findings | +213 / −0 |
| 2026-11-30 09:09 | `bae6564` | `main` | Claude | fix(pipeline): queue ingestion jobs and give them their own thread pool | +230 / −9 |
| 2026-11-30 09:12 | `3f7bfbd` | `main` | Claude | fix(videos): run reindex off the event loop and refuse it during a job | +152 / −10 |
| 2026-11-30 09:14 | `4dea8af` | `main` | Claude | perf(search): load each video's index once and reuse it across searches | +122 / −7 |
| 2026-11-30 09:16 | `70dc205` | `main` | Claude | fix(pipeline): give each ingestion run its own keyframe folder | +115 / −8 |
| 2026-11-30 09:17 | `98e6f1a` | `main` | Claude | fix(metadata): keep chart_processor's figure text in metadata and exports | +73 / −16 |
| 2026-11-30 09:18 | `ce56a5b` | `main` | Claude | fix(verifier): stop the mock verifier from describing images it never saw | +27 / −10 |
| 2026-11-30 09:19 | `1190631` | `main` | Claude | fix(verifier): give the keyframe bonus only when the keyframe file exists | +14 / −2 |
| 2026-11-30 09:20 | `fb1d207` | `main` | Claude | fix(media): serve the video stream route from the threadpool | +14 / −1 |
| 2026-11-30 09:20 | `9d3b761` | `main` | Claude | fix(videos): refuse undecodable uploads when a real segmenter runs | +115 / −2 |
| 2026-11-30 09:21 | `4c24202` | `main` | Claude | chore(docker): publish the API on localhost only, pin uv, keep one worker | +14 / −3 |
| 2026-11-30 09:21 | `d26a2d0` | `main` | Claude | chore(docker): keep backend/data out of the backend image | +3 / −0 |
| 2026-11-30 09:22 | `5c200ac` | `main` | Claude | fix(frontend): load every lecture, not only the first 100 | +13 / −5 |
| 2026-11-30 09:22 | `5166537` | `main` | Claude | fix(frontend): release the upload probe's blob URL when metadata fails | +6 / −0 |
| 2026-11-30 09:22 | `3f76304` | `main` | Claude | fix(frontend): let a failed upload be removed from the sidebar | +22 / −7 |
| 2026-11-30 09:22 | `9616d7d` | `main` | Claude | fix(frontend): show a lecture's slides when it is opened | +23 / −13 |
| 2026-11-30 09:23 | `ac7f788` | `main` | Claude | fix(frontend): keep browser connections free while many lectures index | +38 / −8 |
| 2026-11-30 09:25 | `56870f3` | `main` | Claude | docs(audit): record which follow-up audit findings are fixed | +30 / −0 |
| 2026-11-30 09:25 | `7e63a00` | `main` | Claude | fix(frontend): say on the login page that sign-in is a demo | +16 / −0 |
| 2026-11-30 15:00 | `938630d` | `main` | callmelucian | Merge pull request #7 from callmelucian/ccr-f17d76f2-8s4miw *(merge)* | +0 / −0 |
| 2026-11-30 15:01 | `e57670c` | `main` | callmelucian | Merge pull request #8 from callmelucian/ccr-7080bd4f-uh61hg *(merge)* | +0 / −0 |
| 2026-11-30 15:02 | `ded8215` | `main` | callmelucian | Merge pull request #9 from callmelucian/ccr-6438daac-22cev8 *(merge)* | +0 / −0 |
| 2026-11-30 15:12 | `e5426a2` | `main` | callmelucian | Merge pull request #10 from callmelucian/ccr-7080bd4f-uh61hg *(merge)* | +0 / −0 |
| 2026-12-01 20:24 | `91b0e14` | `main` | callmelucian | Merge branch 'ccr-f17d76f2-8s4miw' into main *(merge)* | +0 / −0 |
| 2026-12-01 20:24 | `9636004` | `main` | callmelucian | Merge branch 'final-report' into main *(merge)* | +0 / −0 |
| 2026-12-01 20:24 | `7dfbdee` | `main` | callmelucian | Merge branch 'ccr-38510c97-nr4pgu' into main *(merge)* | +0 / −0 |
| 2026-12-01 22:49 | `36fd404` | `main` | callmelucian | chore(config): drop INGESTION_MAX_CONCURRENT, main already has a job queue | +0 / −6 |
| 2026-12-01 22:49 | `4375edf` | `main` | callmelucian | feat(segmenter): select FastVisualSegmenter with SEGMENTER_BACKEND | +13 / −3 |
| 2026-12-01 22:51 | `165c791` | `main` | callmelucian | fix(ocr): read keyframes from non-ASCII paths and fit 4:3 slides to 720p | +44 / −9 |
| 2026-12-01 22:51 | `95ae3aa` | `main` | callmelucian | fix(ocr): re-OCR the whole slide when an in-place text edit is detected | +92 / −1 |
| 2026-12-01 22:52 | `5879ac2` | `main` | callmelucian | test(segmenter): no segment may be shorter than min_duration | +38 / −0 |
| 2026-12-01 22:53 | `d40e4a0` | `main` | callmelucian | feat(asr): default to distil-small.en for English lectures | +48 / −12 |
| 2026-12-01 22:55 | `1d7464c` | `main` | callmelucian | feat(startup): load the OCR and ASR models in the background at start | +107 / −3 |
| 2026-12-01 23:00 | `dbb707a` | `main` | callmelucian | test(search): compare resolved keyframe paths in the verifier test | +4 / −1 |
| 2026-12-01 23:08 | `41dadd2` | `main` | callmelucian | fix(asr): decode distil-* models without the previous-text prompt | +38 / −0 |
| 2026-12-01 23:32 | `a1c2ef9` | `main` | callmelucian | docs: Final report & slides reworking | +1914 / −300 |
| 2026-12-02 09:08 | `24a0be5` | `main` | callmelucian | docs: Finalize final report | +1174 / −0 |
| 2026-12-02 09:19 | `bef07f0` | `main` | callmelucian | Merge pull request #12 from callmelucian/feat/cpu-ocr-speedup-integration *(merge)* | +0 / −0 |
| 2026-12-02 09:55 | `87ec0ac` | `main` | callmelucian | Merge branch 'main' of https://github.com/callmelucian/cs252-final-project *(merge)* | +0 / −0 |
| 2026-12-02 09:55 | `9c674b0` | `main` | callmelucian | ui: Refining front-end interface | +276 / −56 |
| 2026-12-02 10:49 | `b744c27` | `main` | callmelucian | docs: Updated slide | +3454 / −244 |
| 2026-12-02 11:34 | `81031a4` | `main` | callmelucian | docs + feat: Updates | +446 / −161 |
| 2026-12-02 11:35 | `ae79129` | `main` | callmelucian | Merge pull request #13 from callmelucian/feature/study-notebooks *(merge)* | +0 / −0 |
| 2026-12-02 14:01 | `da1080f` | `main` | callmelucian | docs: New presentation slides | +629 / −80 |
| 2026-12-02 17:27 | `3dbc5f7` | `main` | callmelucian | docs: Finalize presentation slides | +191 / −103 |
| 2026-12-03 09:22 | `7d4745b` | `main` | callmelucian | Merge pull request #14 from callmelucian/feature/study-notebooks *(merge)* | +0 / −0 |
| 2026-12-09 22:53 | `aecf572` | `main` | callmelucian | Slides' | +5930 / −507 |
| 2026-12-10 15:54 | `a30aef8` | `main` | Claude | Merge feat/hf-local-reranker into main *(merge)* | +0 / −0 |
| 2026-12-10 15:54 | `50dab77` | `main` | Claude | Merge Chart/Graph-Processor into main *(merge)* | +0 / −0 |
| 2026-12-10 15:55 | `8ef914f` | `main` | Claude | Merge extra-features-lecture-online into main *(merge)* | +0 / −0 |
| 2026-12-10 15:57 | `c812388` | `main` | Claude | perf(ocr): reuse OCR for a slide shown again later, not only the previous one | +36 / −15 |
| 2026-12-10 22:52 | `514d1c0` | `main` | callmelucian | Finalize slides | +99 / −63 |
| 2026-12-11 10:02 | `6499f0c` | `main` | Claude | docs(report): sync final report with the final presentation slides | +348 / −207 |
| 2026-12-11 10:55 | `0e4008e` | `main` | Claude | docs(report): regenerate Word version of the final report from the synced LaTeX source | +0 / −0 |
| 2026-12-11 16:52 | `3278adb` | `main` | callmelucian | Merge pull request #17 from callmelucian/claude/merge-lecture-outline *(merge)* | +0 / −0 |
| 2026-12-11 16:52 | `916d5a0` | `main` | callmelucian | Merge pull request #16 from callmelucian/claude/merge-hf-local-reranker *(merge)* | +0 / −0 |
| 2026-12-11 16:52 | `23456b4` | `main` | callmelucian | Merge pull request #18 from callmelucian/claude/port-global-ocr-reuse *(merge)* | +0 / −0 |
| 2026-12-11 16:53 | `9fc1cff` | `main` | callmelucian | Merge pull request #15 from callmelucian/claude/merge-chart-graph-processor *(merge)* | +0 / −0 |
| 2026-12-11 16:53 | `b4b6e15` | `main` | callmelucian | Merge pull request #19 from callmelucian/feature/study-notebooks *(merge)* | +0 / −0 |
| 2026-12-11 18:03 | `07f4155` | `main` | callmelucian | Merge pull request #20 from callmelucian/ccr-1c8f6fe9-ekg89h *(merge)* | +0 / −0 |
| 2026-12-12 02:47 | `a7dfbd5` | `main` | Claude | docs(ai-usage): add Tan Minh's AI usage folder compiled from existing logs | +73 / −0 |
| 2026-12-12 03:16 | `4c582b0` | `main` | Claude | Merge branch 'claude/happy-newton-h2p4ue' into main *(merge)* | +0 / −0 |
| 2026-12-12 03:16 | `610ee63` | `main` | Claude | Merge branch 'feat/cpu-segmenter-ocr-speedup' into main (history only) *(merge)* | +0 / −0 |
| 2026-12-12 03:16 | `2cf16fb` | `main` | Claude | Merge branch 'ndhuy' into main *(merge)* | +0 / −0 |
| 2026-12-12 03:16 | `9650104` | `main` | Claude | Merge branch 'ocr-segmenter-profiling' into main *(merge)* | +0 / −0 |
| 2026-12-12 11:52 | `fcaa451` | `final-submission-items` | callmelucian | docs(ai-usage): rebuild combined AI usage log after wording fixes | +8 / −8 |
| 2026-12-12 11:52 | `c469a4b` | `final-submission-items` | callmelucian | docs(submission): build Git commit log and AI usage log | +2818 / −513 |
| 2026-12-12 14:15 | `3aa6c63` | `final-submission-items` | callmelucian | Merge remote-tracking branch 'origin/main' into final-submission-items *(merge)* | +0 / −0 |
| 2026-12-12 14:18 | `d758f96` | `final-submission-items` | callmelucian | docs(submission): add Dang Khoa's AI log and the demo video links | +258 / −51 |
| 2026-12-12 14:25 | `d96ba11` | `final-submission-items` | callmelucian | docs(submission): add Ly Tran Thai's demo video link | +15 / −11 |
| 2026-12-12 14:42 | `331f5c2` | `final-submission-items` | callmelucian | docs(submission): add task assignment export, demo feature names, AI log fixes | +417 / −9 |

## Section 2 — Trần Gia Huy

60 commits, 7 merges, +22,960 / −4,065 lines.

| Date | Hash | Branch | Author | Message | +/− |
|---|---|---|---|---|---|
| 2026-10-21 22:21 | `a2817c3` | `main` | FubuGold | chore: add gitignore for latex temp file | +41 / −1980 |
| 2026-10-27 20:34 | `adb4da1` | `main` | FubuGold | chore: add adr template | +29 / −0 |
| 2026-10-27 21:59 | `e5e06d6` | `main` | FubuGold | chore: update template to include 4 pillars of computational thinking | +7 / −0 |
| 2026-10-27 23:16 | `593a5f2` | `main` | FubuGold | docs: choose tech stack; chore: add personal AI usage | +83 / −0 |
| 2026-10-27 23:16 | `8e35b11` | `main` | FubuGold | docs: choose tech stack; chore: add personal AI usage | +83 / −0 |
| 2026-10-31 13:28 | `2e740da` | `main` | FubuGold | chore: add the current proposal | +268 / −0 |
| 2026-10-31 18:50 | `6e99230` | `main` | FubuGold | chore: extract features from the purposal | +101 / −0 |
| 2026-11-01 22:32 | `827a104` | `main` | FubuGold | docs: add api documentation | +812 / −0 |
| 2026-11-01 22:33 | `c09e1e9` | `main` | FubuGold | Merge branch 'initial-system' of https://github.com/callmelucian/cs252-final-project into initial-system *(merge)* | +0 / −0 |
| 2026-11-04 10:05 | `0b33b81` | `main` | FubuGold | init: init the backend and frontend | +463 / −0 |
| 2026-11-04 15:04 | `fefa57f` | `main` | FubuGold | docs(adr): add accepted backend architecture decision record | +214 / −0 |
| 2026-11-05 15:08 | `794aa9a` | `main` | FubuGold | feat(backend): scaffold api routers, pydantic schemas, and mock services | +616 / −1 |
| 2026-11-05 15:08 | `802a37c` | `main` | FubuGold | chore: update gitignore for backend and frontend stacks and update ai usage log | +67 / −0 |
| 2026-11-05 15:09 | `d6ec3ed` | `main` | FubuGold | ci(docker): add dockerfiles, reverse proxy, compose orchestration, and guide | +281 / −0 |
| 2026-11-05 15:09 | `8670fb9` | `main` | FubuGold | test(backend): add pytest test suite covering all api endpoints | +137 / −0 |
| 2026-11-05 21:43 | `abd4e59` | `main` | FubuGold | docs(architecture): add database adr and high-level system architecture documentation | +538 / −0 |
| 2026-11-05 21:43 | `023d97b` | `main` | FubuGold | feat(database): implement sqlite sqlalchemy models, local storage, and faiss bm25 search indexing | +268 / −1 |
| 2026-11-05 21:44 | `4f82364` | `main` | FubuGold | docs(ai-usage): update week 04 log with database and architecture citations | +16 / −0 |
| 2026-11-07 14:14 | `2ff35c4` | `main` | FubuGold | chore: update gitignore | +2 / −0 |
| 2026-11-08 22:49 | `cb4bd25` | `main` | FubuGold | feat(backend): implement real corpus CRUD with SQLite persistence | +38 / −20 |
| 2026-11-08 22:53 | `a2abcca` | `main` | FubuGold | feat(backend): implement real video upload with file storage | +210 / −94 |
| 2026-11-08 22:53 | `9884946` | `main` | FubuGold | feat(backend): add mock AI pipeline background task | +152 / −0 |
| 2026-11-08 22:55 | `003897b` | `main` | FubuGold | feat(backend): implement real search with FAISS and BM25 indices | +142 / −59 |
| 2026-11-08 22:55 | `3565ecb` | `main` | FubuGold | feat(backend): implement keyframe serving and byte-range video streaming | +147 / −19 |
| 2026-11-08 22:55 | `e38d81c` | `main` | FubuGold | feat(backend): implement real job state tracking | +69 / −24 |
| 2026-11-08 22:56 | `2a067fd` | `main` | FubuGold | docs(ai-usage): update week 04 log for non-AI services implementation | +2 / −0 |
| 2026-11-09 16:44 | `6af448b` | `main` | FubuGold | docs(ai-usage): log week 05 AI usage for metadata services implementation | +3 / −0 |
| 2026-11-09 16:44 | `f278dd6` | `main` | FubuGold | test(backend): add comprehensive tests for metadata extraction, import, and export | +139 / −0 |
| 2026-11-09 16:44 | `49b149c` | `main` | FubuGold | feat(backend): implement video stream metadata extraction and database persistence | +717 / −13 |
| 2026-11-11 08:06 | `1b1c4a8` | `main` | FubuGold | Merge branch 'ocr-dev' into initial-system *(merge)* | +0 / −0 |
| 2026-11-11 16:20 | `340b1d3` | `main` | FubuGold | Merge branch 'initial-system' of https://github.com/callmelucian/cs252-final-project into initial-system *(merge)* | +0 / −0 |
| 2026-11-12 23:17 | `9f6418b` | `main` | FubuGold | docs(adr): document modular input and output contracts for pipeline stages | +370 / −0 |
| 2026-11-12 23:20 | `dc47e93` | `main` | FubuGold | feat(pipeline): implement modular pipeline orchestrator with pluggable ingestion and retrieval stages | +2006 / −343 |
| 2026-11-12 23:21 | `7c8d17b` | `main` | FubuGold | docs(ai-usage): log week 05 citation for pipeline orchestrator and modular reorganization | +7 / −0 |
| 2026-11-14 14:29 | `7efc0db` | `main` | FubuGold | feat(ocr): integrate PP-StructureV3 OCR and layout detector with shared model singleton | +561 / −12 |
| 2026-11-14 14:30 | `1b985e4` | `main` | FubuGold | docs(ai-usage): log week 05 citation for PP-StructureV3 OCR pipeline integration | +2 / −0 |
| 2026-11-15 20:08 | `fce0207` | `main` | FubuGold | feat(asr): integrate faster-whisper ASR engine with PyAV audio decoding and device fallback | +228 / −5 |
| 2026-11-15 20:09 | `9e728fd` | `main` | FubuGold | feat(pipeline): wire ASR and PySceneDetect segmenter real stages via env flags with guide docs | +38 / −4 |
| 2026-11-15 20:09 | `f1b1944` | `main` | FubuGold | feat(segmenter): integrate ndhuy PySceneDetect slide segmenter with dHash64 keyframe fingerprints | +528 / −6 |
| 2026-11-15 20:10 | `4f02923` | `main` | FubuGold | docs(ai-usage): log week 05 citation for ASR and PySceneDetect pipeline integration | +2 / −0 |
| 2026-11-17 20:02 | `a51ca50` | `main` | FubuGold | test(pipeline): divide test suite into unit, integration, and e2e tiers with logging tests | +527 / −0 |
| 2026-11-17 20:02 | `59c3266` | `main` | FubuGold | feat(monitoring): add centralized logging, HTTP request monitoring middleware, and pipeline observability | +115 / −2 |
| 2026-11-17 20:02 | `46861ca` | `main` | FubuGold | feat(pipeline): implement v1 embedder, verifier, ranker figure boost, and query embedding alignment | +341 / −15 |
| 2026-11-17 20:02 | `838d609` | `main` | FubuGold | docs(pipeline): add v1 pipeline ADR, hyperparameter guide, and testing strategy | +435 / −1 |
| 2026-11-17 20:03 | `7a049fe` | `main` | FubuGold | docs(ai-usage): log week 05 citation for v1 pipeline, test tiering, and monitoring | +3 / −0 |
| 2026-11-17 20:06 | `381f5cd` | `main` | FubuGold | Merge branch 'initial-system' of https://github.com/callmelucian/cs252-final-project into initial-system *(merge)* | +0 / −0 |
| 2026-11-17 22:14 | `51a5280` | `main` | FubuGold | feat(config): publish safe env templates, auto-load dotenv, and add config ADR | +323 / −0 |
| 2026-11-19 18:51 | `da174ff` | `main` | FubuGold | feat(pipeline): accelerate ASR with CUDA/VAD, offload worker threads, and fix volume locks (pre-testing) | +185 / −60 |
| 2026-11-19 18:51 | `fbc9976` | `main` | FubuGold | build(docker,deps): migrate to uv package manager with split requirements and cuda support (pre-testing) | +76 / −53 |
| 2026-11-19 18:52 | `64c30f9` | `main` | FubuGold | test(pipeline): sandbox test storage and auto-clean test artifacts on session teardown (pre-testing) | +108 / −0 |
| 2026-11-19 18:52 | `cd6f0a3` | `main` | FubuGold | docs(pipeline): update ADR and hyperparameter specs for ASR and GPU passthrough (pre-testing) | +25 / −15 |
| 2026-11-19 21:46 | `4bc7a04` | `main` | FubuGold | fix(retrieval): reject out-of-domain queries and prevent confidence hallucination (pre-testing) | +168 / −5 |
| 2026-11-19 21:46 | `543d656` | `main` | FubuGold | fix(backend): resolve circular import and support dynamic media streaming types (pre-testing) | +7 / −3 |
| 2026-11-19 21:56 | `e759658` | `main` | FubuGold | Merge branch 'initial-system' of https://github.com/callmelucian/cs252-final-project into initial-system *(merge)* | +0 / −0 |
| 2026-11-19 21:58 | `252de58` | `main` | FubuGold | docs(ai-usage): log week 05 backend retrieval and QA fixes | +1 / −0 |
| 2026-11-19 22:20 | `2d0ad7a` | `main` | FubuGold | merge: merge main into initial-system *(merge)* | +0 / −0 |
| 2026-11-20 14:18 | `a7756d1` | `main` | FubuGold | feat(embedder): upgrade module 5 to siglip2 multimodal 768d embeddings (pre-testing) | +490 / −82 |
| 2026-11-20 14:54 | `065d9f9` | `main` | FubuGold | fix(embedder): unpack BaseModelOutputWithPooling tensor in siglip2 embedder (pre-testing) | +65 / −4 |
| 2026-11-20 15:11 | `5675b88` | `main` | FubuGold | fix(embedder): enforce truncation on siglip2 text input (pre-testing) | +49 / −1 |
| 2026-11-20 15:39 | `b455ee3` | `main` | FubuGold | feat(embedder): implement OCR-weighted chunked mean pooling for siglip2 (pre-testing) | +194 / −45 |
| 2026-11-27 14:41 | `25962a3` | `main` | FubuGold | Merge branch 'claude/audit-fixes' into initial-system *(merge)* | +0 / −0 |
| 2026-11-27 17:55 | `e83ec61` | `main` | FubuGold | Implement Figma upload/prompting UI, corpus drawer, polling fix, and processing timer | +3833 / −721 |
| 2026-11-27 20:08 | `f0b57cf` | `main` | FubuGold | Add /login page, guest preview gate, and Settings & Preferences modal | +1470 / −7 |
| 2026-12-01 12:02 | `5a71f84` | `main` | FubuGold | docs(report): add CS252 final engineering report (LaTeX, PDF, and v2 Word) | +1157 / −0 |
| 2026-12-08 14:31 | `53d9e91` | `main` | FubuGold | feat(auth): add user authentication, role-based access control, and user management | +3549 / −464 |
| 2026-12-10 22:53 | `14dc201` | `main` | FubuGold | feat(auth): add self-service account removal and clear upload queue across sessions | +245 / −6 |
| 2026-12-11 23:24 | `b9ad67d` | `main` | FubuGold | docs(ai-usage): add Gia Huy Weeks 06-10 log and AI usage declaration | +207 / −0 |

## Section 3 — Bùi Đỗ Thiên Ân

25 commits, 4 merges, +7,960 / −3,003 lines.

| Date | Hash | Branch | Author | Message | +/− |
|---|---|---|---|---|---|
| 2026-10-16 20:17 | `d360da3` | `main` | An Thien Bui-Do | Update team contract with new member roles | +3 / −2 |
| 2026-10-21 21:34 | `a224d7b` | `main` | GasmaskChan | docs: update new content | +177 / −251 |
| 2026-11-06 00:08 | `535b444` | `main` | GasmaskChan | feat(frontend): implement desktop input layout and chat stream | +1069 / −329 |
| 2026-11-06 00:57 | `9f03c33` | `main` | GasmaskChan | feat(frontend): implement desktop video preview layout | +1189 / −211 |
| 2026-11-06 00:59 | `d3e99af` | `main` | GasmaskChan | feat(ai-usage): add AI usage | +17 / −0 |
| 2026-11-06 01:23 | `f930538` | `main` | GasmaskChan | refactor(frontend): migrate architecture to React with TypeScript and Vite | +961 / −1046 |
| 2026-11-06 17:42 | `4ae813a` | `main` | Gasmask-Chan | feat(frontend): make the website responsive | +55 / −0 |
| 2026-11-07 15:25 | `e71c524` | `main` | Gasmask-Chan | Merge branch 'initial-system' of https://github.com/callmelucian/cs252-final-project into initial-system *(merge)* | +0 / −0 |
| 2026-11-07 15:25 | `db586ad` | `main` | Gasmask-Chan | feat: Enhance ChatStream with multimodal search hit rendering and evidence display | +1240 / −129 |
| 2026-11-08 18:57 | `94c3666` | `main` | GasmaskChan | refactor(docs): delete unnecessary information | +0 / −1 |
| 2026-11-11 09:05 | `c2f9cd2` | `main` | Gasmask-Chan | feat(frontend): connect byte-range video streaming and automated segment ingestion | +68 / −7 |
| 2026-11-15 21:06 | `cba3e3e` | `main` | GasmaskChan | Merge branch 'initial-system' of https://github.com/callmelucian/cs252-final-project into initial-system *(merge)* | +0 / −0 |
| 2026-11-15 21:06 | `3e381d9` | `main` | GasmaskChan | (frontend) feat: add collapsible video input layout | +1065 / −383 |
| 2026-11-17 09:10 | `7d180c5` | `main` | Gasmask-Chan | fix(frontend) | +199 / −66 |
| 2026-11-17 21:09 | `01e71ac` | `main` | GasmaskChan | fix(frontend): increase API size for post video | +37 / −1 |
| 2026-11-18 08:52 | `a6a1455` | `main` | Gasmask-Chan | feat(frontend): add warning icon | +96 / −8 |
| 2026-11-19 21:40 | `7b67e87` | `main` | GasmaskChan | fix(frontend): scope preview sidebar to video-specific search hits and polish QA UX | +209 / −90 |
| 2026-11-21 11:15 | `a660fe4` | `main` | Gasmask-Chan | docs(ai-usage): add week-07 AI consultation log for frontend UI enhancements | +1 / −0 |
| 2026-11-21 11:15 | `9cff20a` | `main` | Gasmask-Chan | feat(frontend): update indexing indicators, typography, and responsive layout | +247 / −171 |
| 2026-11-27 00:09 | `9be3bff` | `main` | GasmaskChan | feat(frontend): redesign video preview with YouTube-style overlay controls, scrubbing, and collapsible panel | +626 / −55 |
| 2026-11-27 20:21 | `35aa055` | `main` | GasmaskChan | feat(frontend): add video preview gestures, speed slider, offline fallback, and IBM Plex Mono typography | +426 / −98 |
| 2026-11-27 20:22 | `f9d3e41` | `main` | GasmaskChan | Merge remote-tracking branch 'origin/initial-system' into initial-system *(merge)* | +0 / −0 |
| 2026-12-04 14:54 | `4d356d7` | `main` | Gasmask-Chan | feat(frontend,backend): add left-edge hover sidebar expand and 5 GiB app storage quota | +99 / −27 |
| 2026-12-09 18:18 | `ebebcdd` | `main` | GasmaskChan | fix(frontend): hide idle cursor, remove hover tooltip, and shorten control hide delay | +12 / −3 |
| 2026-12-11 20:41 | `31ad1a7` | `main` | GasmaskChan | fix slides | +12 / −12 |
| 2026-12-11 20:47 | `ad0f9e5` | `main` | GasmaskChan | add pptx | +0 / −0 |
| 2026-12-11 21:58 | `7032c83` | `main` | GasmaskChan | fix report | +124 / −113 |
| 2026-12-11 22:35 | `83187c3` | `main` | GasmaskChan | Merge branch 'main' of https://github.com/callmelucian/cs252-final-project *(merge)* | +0 / −0 |
| 2026-12-11 22:35 | `4830195` | `main` | GasmaskChan | add ai-usage summarization and video-demo link | +28 / −0 |

## Section 4 — Nguyễn Đức Huy

20 commits, 1 merges, +5,830 / −209 lines.

| Date | Hash | Branch | Author | Message | +/− |
|---|---|---|---|---|---|
| 2026-11-06 22:44 | `4cfe870` | `main` | SpheraXX | docs(format): add data format spec v0.1, example and H04 plan | +302 / −0 |
| 2026-11-06 22:44 | `218c3d4` | `main` | SpheraXX | docs(dataset): add dataset candidates for benchmark corpus | +46 / −0 |
| 2026-11-06 22:44 | `0e28efb` | `main` | SpheraXX | feat(lpm-trial): add LPM preprocessing trial scripts and results | +576 / −0 |
| 2026-11-06 22:45 | `2de54c8` | `main` | SpheraXX | docs(h04): record git commit log | +437 / −0 |
| 2026-11-06 22:45 | `72ea0fc` | `main` | SpheraXX | docs(h04): add development report, screenshots and AI usage | +112 / −0 |
| 2026-11-06 22:45 | `6b91778` | `main` | SpheraXX | feat(preprocessing): add slide video pipeline CLI and validator | +296 / −0 |
| 2026-11-06 22:59 | `f822269` | `main` | SpheraXX | fixing typo | +6 / −6 |
| 2026-11-12 20:18 | `a40f7ba` | `main` | SpheraXX | Merge remote-tracking branch 'origin/main' into ndhuy *(merge)* | +0 / −0 |
| 2026-11-12 20:19 | `6c02a5a` | `main` | SpheraXX | docs(w05): revise presentation slides after instructor feedback | +975 / −0 |
| 2026-11-12 20:22 | `0968099` | `main` | SpheraXX | docs(w05): add PowerPoint export of the revised slides | +4 / −0 |
| 2026-11-12 21:55 | `49a1c70` | `main` | SpheraXX | docs(w05): move parameter 2 to appendix, widen problem input | +103 / −143 |
| 2026-11-12 21:59 | `a4ed43b` | `main` | SpheraXX | docs(w05): clarify cost definition and pattern on slide 14 | +8 / −7 |
| 2026-11-27 23:52 | `b2f074d` | `main` | SpheraXX | feat(profiling): add segmenter and OCR profiling script | +1022 / −0 |
| 2026-11-27 23:52 | `4547253` | `main` | SpheraXX | feat(profiling): add LPM manual slide boundaries for segmenter scoring | +0 / −0 |
| 2026-12-04 23:32 | `501f09e` | `main` | SpheraXX | feat(frontend): add the Local (Hugging Face) choice to Settings | +11 / −6 |
| 2026-12-04 23:32 | `5c604a2` | `main` | SpheraXX | feat(search): offer Local (Hugging Face) as an AI model choice | +48 / −11 |
| 2026-12-04 23:32 | `f9ac08f` | `main` | SpheraXX | feat(verifier): add a local Hugging Face cross-encoder verifier | +311 / −0 |
| 2026-12-04 23:33 | `5e5be04` | `main` | SpheraXX | feat(eval): compare verifiers with --ai-provider and add labelled queries | +12 / −4 |
| 2026-12-11 22:06 | `ae7db85` | `main` | SpheraXX | docs(ai-usage): add Duc Huy's AI usage folder (summary, weekly logs, demo video slot) | +140 / −0 |
| 2026-12-11 23:06 | `0d154e5` | `main` | SpheraXX | docs(submission): add draft Git Commit Log (summary, per-member logs, generator scripts) | +1366 / −0 |
| 2026-12-11 23:26 | `fd7bc88` | `main` | SpheraXX | docs(submission): detect repeated commits by patch-id, not by message | +55 / −32 |

## Section 5 — Lý Trần Thái

9 commits, 0 merges, +15,690 / −539 lines.

| Date | Hash | Branch | Author | Message | +/− |
|---|---|---|---|---|---|
| 2026-10-16 21:37 | `b54af0d` | `main` | Lý Trần Thái | Update team contract with member roles and guidelines | +2 / −2 |
| 2026-10-19 20:09 | `b6cd6b6` | `main` | LyTranThai | Testing | +3699 / −0 |
| 2026-11-21 13:38 | `7b96722` | `main` | LyTranThai | Single image processing | +2590 / −0 |
| 2026-11-21 13:41 | `39aa167` | `main` | LyTranThai | a | +793 / −3 |
| 2026-11-21 13:59 | `823f87f` | `main` | LyTranThai | Done | +384 / −8 |
| 2026-12-01 10:30 | `8b3d481` | `main` | LyTranThai | new model | +788 / −18 |
| 2026-12-02 13:49 | `1447bcc` | `main` | LyTranThai | Final | +7081 / −430 |
| 2026-12-04 06:15 | `eb0b25f` | `main` | LyTranThai | docs(asr,chart): finalize handover reports and main convergence notes | +98 / −78 |
| 2026-12-12 08:59 | `6004da5` | `main` | LyTranThai | docs(ai-usage): add Tran-Thai weekly logs and AI usage declaration | +255 / −0 |

## Section 6 — Trần Đăng Khoa

14 commits, 1 merges, +3,597 / −412 lines.

| Date | Hash | Branch | Author | Message | +/− |
|---|---|---|---|---|---|
| 2026-10-16 20:58 | `1c3d18e` | `main` | trankhoa8581 | docs: Update team contract with new member roles | +1 / −0 |
| 2026-10-21 19:54 | `8852a70` | `main` | trankhoa8581 | docs: add task_distribution.md | +74 / −0 |
| 2026-12-01 20:12 | `3da7d46` | `main` | trankhoa8581 | docs(pipeline): add CPU ingestion profiler and document segmenter/OCR tuning vars | +251 / −16 |
| 2026-12-01 20:12 | `31f0955` | `main` | trankhoa8581 | perf(ocr): use DocLayout-S and tiny tier on CPU, 720p resize, V3 JSON parser, and incremental diff OCR | +748 / −118 |
| 2026-12-01 20:12 | `5a7d670` | `main` | trankhoa8581 | perf(segmenter): add 1-pass low-res FastVisualSegmenter with grid diff and batch keyframes | +449 / −11 |
| 2026-12-01 20:12 | `dd54d40` | `main` | trankhoa8581 | docs(pipeline): add CPU ingestion profiler and document segmenter/OCR tuning vars | +251 / −16 |
| 2026-12-01 20:12 | `2fc4168` | `main` | trankhoa8581 | perf(pipeline): enable global OCR reuse and limit concurrent CPU ingestions | +84 / −18 |
| 2026-12-01 20:12 | `cc4d36d` | `main` | trankhoa8581 | perf(ocr): use DocLayout-S and tiny tier on CPU, 720p resize, V3 JSON parser, and incremental diff OCR | +748 / −118 |
| 2026-12-01 20:12 | `bbcb2fd` | `main` | trankhoa8581 | perf(segmenter): add 1-pass low-res FastVisualSegmenter with grid diff and batch keyframes | +449 / −11 |
| 2026-12-01 22:00 | `1633783` | `main` | trankhoa8581 | chore(ocr): update ppstructurev3_fast_cpu benchmark results | +3 / −0 |
| 2026-12-01 22:00 | `0086195` | `main` | trankhoa8581 | fix(ocr): keep layout accuracy while harvesting table text and inline formulas | +217 / −52 |
| 2026-12-01 22:00 | `5cc0658` | `main` | trankhoa8581 | chore(ocr): update ppstructurev3_fast_cpu benchmark results | +3 / −0 |
| 2026-12-01 22:00 | `200d424` | `main` | trankhoa8581 | fix(ocr): keep layout accuracy while harvesting table text and inline formulas | +217 / −52 |
| 2026-12-12 12:43 | `1cb200a` | `main` | trankhoa8581 | docs(ai-usage): add Dang Khoa AI usage folder, weekly logs, and demo link | +102 / −0 |
| 2026-12-12 12:45 | `3b10229` | `main` | trankhoa8581 | Merge pull request #21 from callmelucian/docs/ai-usage-dang-khoa *(merge)* | +0 / −0 |

## Section 7 — Ngô Tấn Đạt

3 commits, 1 merges, +1,374 / −24 lines.

| Date | Hash | Branch | Author | Message | +/− |
|---|---|---|---|---|---|
| 2026-10-16 20:52 | `bbc7205` | `main` | diamondzone1 | Merge pull request #1 from callmelucian/tandat *(merge)* | +0 / −0 |
| 2026-10-16 20:52 | `4cbb1bb` | `main` | TanDat | add role in team_contract | +1 / −0 |
| 2026-12-07 13:47 | `8c9c132` | `main` | TanDat | feat(lecture-outline): add CPU chapter generation and notebook integration | +1315 / −24 |
| 2026-12-12 03:31 | `1077629` | `main` | TanDat | docs(ai-usage): add Tan-Dat weekly project log | +58 / −0 |
