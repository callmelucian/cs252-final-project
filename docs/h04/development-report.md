# H04 Development Report: Slide-video preprocessing pipeline

*Nguyễn Đức Huy (25125014, SpheraXX) · Group 05 · 2026-11-06*

## 1. Feature

A command-line tool that turns one slide-based lecture video into `segments.json`
following our [Data Format Spec v0.1](../data-format-spec.md): one record per slide with its time
span, keyframe, keyframe hash, OCR lines and spoken words. This is the offline preprocessing step
of the project (proposal §4.4, steps 1–4) for the slide-video categories.

```bash
python -m src.preprocessing.run VIDEO.mp4 --id lpm_dEh_Zk9d0sE --out OUT_DIR --category bio_chem_slide
```

```mermaid
flowchart LR
    V[video.mp4] --> S[detect_slides<br/>PySceneDetect, t=8, 2 fps]
    S --> K[keyframe 1 s before end<br/>+ dHash64]
    V --> A[audio 16 kHz] --> R[faster-whisper<br/>large-v3-turbo, word timestamps]
    K --> O[RapidOCR PP-OCRv6<br/>normalized bbox]
    R --> AL[word -> segment by start time]
    K --> E[segments.json v0.1]
    O --> E
    AL --> E
    E --> VAL[validate.py]
```

Code: `src/preprocessing/`
| File | Role |
|---|---|
| `pipeline.py` | Segmentation, keyframes + hash, ASR, OCR, export |
| `validate.py` | Checks a `segments.json` against spec v0.1 (fields, IDs, contiguous spans, bbox range, words inside their segment) |
| `run.py` | CLI: runs the pipeline then the validator |
| `eval_segmenter.py` | Scores slide cuts against LPM's manual boundaries |

Out of scope: figure detection, embeddings, animation/screencast segmentation, search.

## 2. How it was developed (spec-first, phased)

| Phase | What I did | Artifact |
|---|---|---|
| Explore | Read the proposal, the LPM dataset and its preprocessing scripts; ran LPM's pipeline on its first 5 videos with free tools (Google ASR → faster-whisper, MTurk → PySceneDetect, Tesseract → RapidOCR) | `lpm_trial/README.md` |
| Measure | Swept the scene-detect threshold against LPM's manual slide labels: LPM's suggested 2.0 gives F1 0.28, **8 gives F1 0.91** | `lpm_trial/scripts/sweep.py` |
| Stress test | Same pipeline on 3Blue1Brown (animation) and The Cherno (screencast): slides work, animation fails (115 s segment, transient text missed by OCR) | `lpm_trial/README.md` |
| Specify | Wrote the shared data format (manifest, segments, queries, ground truth, results) with room for animation (v0.2) | `docs/data-format-spec.md`, `docs/examples/segments.example.json` |
| Plan | Feature scope, work split for Team B, tasks | `docs/plan-h04-slide-pipeline.md` |
| Implement | Packaged the trial scripts into one module with a CLI and a validator; switched segmentation to 2 fps sampling for speed | `src/preprocessing/` |
| Verify | End-to-end run + validator; segmenter F1 on 5 LPM videos | `docs/h04/*.txt`, screenshots |

AI (Claude Code) wrote most of the code and documents from my prompts; I chose the scope and
the trade-offs (keep LPM's layout for the trial, threshold 8, normalized bbox, slide-only scope),
reviewed outputs, and checked results against LPM labels and the videos themselves.

## 3. Results

End-to-end run on LPM `dEh_Zk9d0sE` (biology, 9 min, RTX 3060 laptop) — `run-log-bio2.txt`:

```text
[segment]  12 slides in 5.0s
[keyframe] 12 keyframes in 1.3s
[asr]      1648 words in 23.3s
[ocr]      75 lines in 13.6s
[validate] OK
[total]    43.2s
```

Slide segmentation vs LPM manual boundaries (±3 s), 5 videos, 3.6 h — `segmenter-f1.txt`:

| Setting | Precision | Recall | F1 |
|---|---|---|---|
| Every frame (trial) | 0.89 | 0.93 | **0.91** |
| 2 fps sampling (this feature, faster) | 0.69 | 0.93 | **0.80** |

Sampling at 2 fps keeps recall but adds false cuts, mostly on `dC93OcrNX6c` (74 cuts vs 19
manual: bullet animations). Next step: re-tune the threshold for 2 fps sampling.

## 4. Screenshots

| | |
|---|---|
| Keyframe with OCR boxes and segment info | ![](screenshots/ocr-boxes.jpg) |
| All 12 keyframes with time spans | ![](screenshots/keyframes.jpg) |

## 5. Known limits

- Bullet-by-bullet slide animations are cut into several segments.
- Animation videos (3Blue1Brown) need sentence- or window-based segments and dense OCR (spec v0.2).
- OCR uses RapidOCR's default `ch` pack; team still to choose the engine from the `ocr-dev` benchmark.
- Figures are not detected (`figures: []`).
