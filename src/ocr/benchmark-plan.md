# OCR Quality Check Plan (v3, not implemented)

> Purpose: a **quick quality check** of OCR models that are already benchmarked publicly. We want to see how they behave on lecture slides with academic text and LaTeX formulas. This is not a new benchmark.
> Size: **50 images, English only, existing ground truth (GT) wherever possible.**
> Related: `technical-specification.md`. Updated: 2026-11-03.

## 0. Constraints

| Decision | Effect |
|---|---|
| Two tiers: GPU batch (our corpus) + CPU online (user uploads) | Both tiers run on the same 50 images |
| Formulas as LaTeX | Formula GT must be LaTeX, so OmniDocBench is the main source |
| Vietnamese postponed | English only. The `lang` field stays in the schema for later. |
| Minimal manual work | **No hand annotation from scratch.** Use existing GT. Manual work is limited to optional review. |

> **Implementation update (2026-11-03):** the LectureVideoDB download link is dead (HTTP 404). VideoDB OCR needs a VideoDB account and contains almost no lecture slides. The implemented set therefore uses **only OmniDocBench**: 35 slides with formulas + 15 text-only slides (all 44 English formula slides were candidates), each with a `video480` degraded copy, for 100 images in total. Real video frames are deferred to the optional review-tool path. The code is in `benchmark/`; see `benchmark/README.md`.

## 1. Data (50 images, all with existing GT)

| Source | Count | GT available | Covers |
|---|---|---|---|
| [OmniDocBench](https://huggingface.co/datasets/opendatalab/OmniDocBench) `PPT2PDF` slides | **35** (prefer pages with formula blocks) | Text + formula LaTeX + tables | Clean slides, academic text, formulas |
| [LectureVideoDB](https://cvit.iiit.ac.in/research/projects/cvit-projects/lecturevideodb) frames | **15** | Word-level text | Real video frames (camera, blur, compression) |

**Video-like conditions without new annotation:** we also make a *degraded copy* of each OmniDocBench slide (downscale to 720p/480p, JPEG compression, slight blur and perspective). The GT stays valid, so we can test formula OCR under video conditions for free. These are variants of the same 35 slides, not extra images to annotate.

Not used this round: M3AV (access unverified), self-collected lecture frames, Vietnamese. If OmniDocBench has fewer than ~15 slides with formulas, fill the gap with ≤ 10 self-collected frames. Those frames go through the review tool (§3) instead of being annotated from scratch.

## 2. Pipeline (scripted, no manual steps)

1. **Fetch**: download the OmniDocBench JSON + images and the LectureVideoDB zip.
2. **Select**: filter OmniDocBench by `data_source == PPT2PDF` and rank by number of formula blocks. Pick 35. Pick 15 LectureVideoDB frames at random with a fixed seed.
3. **Convert** both to one GT schema: `{id, source, attrs, text, formulas[]}`. Text is concatenated in reading order. Formulas are normalized LaTeX.
4. **Degrade**: write the degraded variants of the OmniDocBench slides.
5. **Run models** through a small adapter per system. Each adapter writes plain text + a list of LaTeX formulas.
6. **Score + report**: one markdown table, overall and split by source (clean / degraded / real video).

## 3. Review tool (only if self-collected frames are needed)

A single-page local tool (Gradio or plain HTML + KaTeX):
- Left: the image. Right: the text and LaTeX pre-filled from Chandra OCR 2's output, with a live **KaTeX preview** of each formula.
- Buttons: **Accept**, **Edit → Save**, **Skip**. Saves to `gt/<id>.json` in the same schema.
- Expected cost: about 1–2 min per frame, because it is reviewing, not typing.

## 4. Metrics (kept minimal)

| Metric | For |
|---|---|
| CER (character error rate) + bag-of-words F1 | Text quality (bag-of-words F1 does not depend on reading order) |
| Normalized LaTeX edit distance (OmniDocBench images only) | Formula quality |
| Seconds per image + peak memory | CPU tier on a team laptop; GPU tier on Kaggle (2x T4) |

Dropped from v2: CDM, BLEU, key-term recall and inter-annotator agreement. They are too heavy for a quality check.

## 5. Systems

| Tier | System |
|---|---|
| CPU | **A** PP-OCRv6 `small`, text only (baseline) |
| CPU | **B** PP-StructureV3 (PP-OCRv6 + layout + PP-FormulaNet-S) |
| GPU | **C** PaddleOCR-VL-1.6 |
| Reference (optional) | **D** Chandra OCR 2 |

## 6. Effort

| Work | Who | Time |
|---|---|---|
| Scripts for §2 (fetch, select, convert, degrade, run, score) | Claude | One session |
| Review tool (§3), only if needed | Claude | Part of the same session |
| Running GPU models on Kaggle (2x T4 in parallel) | User | ~30 min, mostly waiting |
| **Deferred user tasks** (do at the end) | User | see below |

### Deferred user tasks
- [ ] Download LectureVideoDB (`IIIT-CVid.zip`) if it needs a manual form or login. Confirm its usage terms.
- [ ] Glance over the 50 selected images (~5 min) and swap out any bad picks.
- [ ] Run the Kaggle notebook (`benchmark/kaggle_gpu.ipynb`, 2x T4) for the GPU tier (C, optionally D).
- [ ] *(Only if self-collected frames are added)* review ≤ 10 frames in the review tool (~15 min).
- [ ] Write the results into the final report / ADR.

## 7. Folder layout

```
src/ocr/benchmark/
  manifest.csv      # id, source, attrs, license note
  data/             # git-ignored: images + degraded variants
  gt/               # one JSON per image
  scripts/          # fetch, select, convert, degrade
  runners/          # one adapter per system
  review_tool/      # only if needed
  evaluate.py
  results/
```

## 8. Later
- Vietnamese subset using the same schema + review tool; bring back VietOCR and SenOCR-Vi.
