# H04 plan: Slide-video preprocessing pipeline

*Team B (Khoa, Đạt, Huy) · draft 2026-11-06 · H04 deadline: **to confirm***

Lab04 asks each of us to vibe-code **one feature** of the project spec-first
(spec → plan → tasks → implement) and submit: source code, screenshots, a development report,
git commit log, and AI usage. This plan proposes one shared feature split into three parts,
so each person has their own part to describe in the report.

## 1. Feature

**Input:** one lecture video file (slide-based: LPM, CS231n, MIT 6.S191).
**Output:** `segments.json` in [Data Format Spec v0.1](data-format-spec.md) + one keyframe per segment.

```mermaid
flowchart LR
    V[video.mp4] --> S[Segmenter<br/>PySceneDetect t=8]
    S --> K[Keyframes + hash]
    V --> A[Audio] --> R[ASR<br/>faster-whisper]
    K --> O[OCR<br/>best engine from ocr-dev]
    R --> AL[Align words to segments]
    K --> E[Export segments.json v0.1]
    O --> E
    AL --> E
    E --> VAL[Validate against spec]
```

Out of scope for H04: figures, embeddings, animation/screencast segmentation (v0.2), search.

**Done when:**
- Runs end to end on the 5 LPM trial videos and 2 CS slide videos (CS231n L9, MIT 6.S191 L1).
- Every output passes the validator.
- Segmenter F1 ≥ 0.85 against LPM manual boundaries (trial got 0.91).
- Runs on one laptop (CPU; GPU optional for ASR).

## 2. Work split (proposal, to agree)

| Part | Owner | What | Starting point |
|---|---|---|---|
| **A. Segmenter + keyframes + export + validator** | Huy | Slide cuts (t=8, min 2 s, sample ~2 fps), keyframe 1 s before end, dHash, write `segments.json`, JSON validator, LPM F1 evaluation | `lpm_trial/scripts/segment.py`, `export_json.py`, `evaluate.py` |
| **B. ASR + word alignment** | Đạt | faster-whisper large-v3-turbo (GPU / CPU fallback, Kaggle optional), word timestamps **with confidence**, assign words to segments by `start` | Đạt's existing faster-whisper code; `lpm_trial/scripts/asr.py` |
| **C. OCR** | Khoa | Pick engine from `ocr-dev` (PP-OCRv6 vs PP-StructureV3) **on our keyframes**, `en` language pack, output `{text, bbox, confidence, kind}` | `ocr-dev` benchmark; `lpm_trial/scripts/ocr_and_spoken.py` |

Interfaces between parts (so we can work in parallel):
- A gives B and C: `segments` with `start`, `end`, `keyframe` path.
- B returns: list of `{word, start, end, confidence}` for the whole video.
- C returns: per keyframe, list of `{text, bbox, confidence, kind}` with normalized `[x1, y1, x2, y2]`.
- A merges them into `segments.json`.

## 3. Phases (Spec Kit style)

| Phase | Output | When |
|---|---|---|
| 1. Spec | Agree on [data-format-spec.md](data-format-spec.md) (open questions §9) + this plan | 06/11 night |
| 2. Plan | Module layout below, Mermaid diagram above, interfaces §2 | 06/11 night |
| 3. Tasks | One GitHub issue / checklist item per task in §4 | 06/11 night |
| 4. Implement | Code + unit tests per part, one commit per task | 07/11 |
| 5. Verify | Run on 7 videos, F1 table, screenshots | 07/11 (Phase 1 meeting) – 08/11 |
| 6. Report | Development report (own part), `git log` export, AI usage | by H04 deadline |

Module layout (Python, branch `feature/preprocessing` from `main`; each person on
`<initials>/<part>` and merges into it):

```text
src/preprocessing/
  segmenter.py      # A
  keyframes.py      # A
  asr.py            # B
  align.py          # B
  ocr.py            # C
  export.py         # A
  validate.py       # A
  run.py            # A: CLI, runs all steps for one video
tests/preprocessing/
```

## 4. Tasks

| # | Task | Owner |
|---|---|---|
| 1 | Freeze spec v0.1 after team review | all |
| 2 | `segmenter.py` with frame sampling (~2 fps) and saved metrics for re-thresholding | Huy |
| 3 | `keyframes.py`: extract frame, dHash | Huy |
| 4 | `asr.py`: faster-whisper, word timestamps + confidence, CPU fallback | Đạt |
| 5 | `align.py`: words → segments | Đạt |
| 6 | OCR engine comparison on ~50 keyframes from `lpm_trial` | Khoa |
| 7 | `ocr.py`: chosen engine, normalized bbox, `kind` | Khoa |
| 8 | `export.py` + `validate.py` | Huy |
| 9 | `run.py` CLI: `python -m src.preprocessing.run video.mp4 --out corpus/videos/<id>` | Huy |
| 10 | Tests: 1 short clip (LPM bio-2, 9 min) end to end; unit tests per module | each owner |
| 11 | Run on 7 videos, F1 vs LPM, timing table, screenshots | all |

## 5. Screenshots for the submission

- CLI run log with per-step timings.
- A keyframe with its OCR boxes drawn.
- `segments.json` open in an editor / JSON viewer.
- F1 table (segmenter vs LPM manual).

## 6. Risks

| Risk | Mitigation |
|---|---|
| OCR engine not chosen in time | Start with PP-OCRv6 small (already works in the trial), swap later behind `ocr.py` |
| Kaggle setup issues (Paddle vs torch clash seen on `ocr-dev`) | Everything runs locally first; Kaggle only for speed |
| Overlap with `initial-system` backend | We only write `segments.json`; backend import is a later task with Gia Huy |
| Benchmark queries (b3) still due | Queries are written on the same 7 videos, so outputs here help write gold spans |
