# OCR Benchmark Plan (draft, not implemented)

> Goal: a set of about 100 lecture-slide images with ground truth (GT) for choosing the OCR engine. The set covers Vietnamese, academic-rich text and formulas.
> Related: `technical-specification.md`. Research date: 2026-11-03.

## 1. Existing datasets we can borrow from

No public dataset covers *Vietnamese + lecture video frames + formulas* together, so we build our own set. Existing sets supply part of it and give us cross-checks.

| Dataset | What it has | GT quality | Fit | Caveats |
|---|---|---|---|---|
| [OmniDocBench](https://huggingface.co/datasets/opendatalab/OmniDocBench) (CVPR 2025) | 1,651 document pages, including a `PPT2PDF` slide subset (~133 pages in v1.5). Text, formulas in LaTeX, tables in HTML/LaTeX. Has its own evaluation code. | High (partly model pre-labelled, then human checked) | Clean slides with formulas, EN/ZH | No Vietnamese. Rendered PDFs, not video frames. Research-only license. |
| [LectureVideoDB](https://cvit.iiit.ac.in/research/projects/cvit-projects/lecturevideodb) (ICFHR 2018) | 5,000+ frames from 24 courses. Word boxes + text. Slides, whiteboard, paper. | Manual, word-level | Real video frames, camera noise | English only. No LaTeX. License not stated. |
| [M3AV](https://github.com/Jack-ZC8/M3AV-dataset) (ACL 2024) | ~1,100 academic lecture videos (CS, math, bio-med) with human-annotated slide text | Manual | Academic-rich, math lectures | Formula format and frame access not confirmed (may need YouTube download). Check LICENSE. |
| [VideoDB OCR](https://alphaxiv.org/benchmarks/videodb/videodb-ocr) | 1,477 annotated frames (code editors, news, lectures), MIT license | Manual | Video compression artifacts | Few lecture frames. English. |
| UIT-DODV, ViOCRVQA | Vietnamese document layout / scene-text VQA | n/a | Not usable for slide OCR | No line-level slide transcripts |

**Decision:** about 60% self-collected and self-annotated (all Vietnamese and mixed-language slides), about 40% sampled from OmniDocBench-slides, LectureVideoDB and M3AV (English academic text and formulas, with GT already available).

## 2. Composition (~100 images)

Stratify so that each attribute has at least ~20 samples, enough to report per-group scores.

| Axis | Buckets (target count) |
|---|---|
| Language | Vietnamese 45 · English 35 · Mixed VI+EN 20 |
| Content | Plain academic text 35 · Formula-heavy 30 · Tables / code / diagram labels 20 · Dense mixed (text + formula + figure) 15 |
| Capture | Screen-recorded / exported slide 60 · Camera-filmed projector 25 · Low-res or heavily compressed (≤ 480p) 15 |
| Subject | CS, math/statistics, physics/engineering, economics/biology (spread across them) |

Vietnamese sources: open lectures on YouTube (Vietnamese university OCW channels and similar), plus our own course recordings with lecturer consent. Store **source URL + timestamp** in the manifest instead of redistributing the frames (copyright).

Frame selection: run the same keyframe and dedup step the product will use, then pick by hand to fill the buckets. This makes the benchmark match production input.

## 3. Ground-truth annotation

1. **Pre-label** each image with the strongest model available (Chandra OCR 2 on Colab, or a frontier VLM API). Output: Markdown with `$...$` / `$$...$$` LaTeX.
2. **Human correction** in a simple editor (side-by-side image + Markdown). Each image is corrected by one teammate and reviewed by a second. Check 20% of images double-blind and report agreement (CER between annotators).
3. **Annotation guidelines** (write before starting):
   - Unicode **NFC** for Vietnamese. Precomposed diacritics only.
   - Reading order: top→bottom, left→right by block. Skip slide numbers, logos and watermarks. Record them as `ignore` regions.
   - Formulas in LaTeX, normalized (e.g., `\left(`→`(`, no spacing commands). Inline vs display flag.
   - Text inside figures/charts: transcribe axis labels and titles only.
   - Tag each image with its bucket attributes and a **key-term list** (5–10 terms a student might search for).
4. Budget: ~5–10 min per image after pre-labelling → **~10–15 person-hours** for 100 images.

Per-image GT file (`gt/<id>.json`):
```json
{
  "id": "vi_cs_017",
  "source": {"url": "...", "timestamp": "00:12:54"},
  "attrs": {"lang": "vi", "content": "formula", "capture": "screen"},
  "blocks": [
    {"type": "text", "text": "Hàm mất mát cross-entropy", "bbox": [x, y, w, h]},
    {"type": "formula", "latex": "L = -\\sum_i y_i \\log \\hat{y}_i", "display": true}
  ],
  "key_terms": ["cross-entropy", "hàm mất mát", "softmax"]
}
```
Boxes are optional: we score on text, so they are only needed to debug detection failures.

## 4. Metrics

| Metric | Measures | Notes |
|---|---|---|
| **CER / WER** on text blocks | General accuracy | After NFC + whitespace normalization. Order-agnostic variant: bag-of-words F1, so reading-order differences do not dominate. |
| **Diacritic error rate** | Vietnamese specifically | CER on the full string minus CER after stripping tone marks = errors caused by diacritics only |
| **Formula edit distance / BLEU** on normalized LaTeX token sequences | Formula accuracy | CDM (OmniDocBench's metric) is more faithful but heavier. Use it only if time allows. Plain-text engines get a "symbol recall" score instead. |
| **Key-term recall** | What the product needs: can a prompt find this slide? | % of the GT `key_terms` found (fuzzy, diacritic-aware) in the OCR output |
| **Latency** (s/image, p50/p95) and **peak RAM/VRAM** | Speed / deployability | Reference machines: one team laptop CPU and Colab T4 |

Report every metric overall **and per bucket** (language × content × capture).

## 5. Systems to compare

| ID | System | Hardware |
|---|---|---|
| A | PP-OCRv6 `small` and `medium` (detection + recognition), OpenVINO/ONNX | CPU |
| B | PP-OCRv6 detection + VietOCR `vgg_seq2seq` | CPU |
| C | B + layout detection (PP-DocLayout) routing formula regions to **PP-FormulaNet-S** (58M params). PaddleOCR's PP-StructureV3 pipeline bundles this. | CPU |
| D | SenOCR-Vi (and base PaddleOCR-VL-1.6 as control) | Colab T4 / GPU |
| E | Chandra OCR 2, *upper-bound reference only* | Colab / API |

## 6. Proposed layout (when implementing)

```
src/ocr/benchmark/
  manifest.csv          # id, source url, timestamp, bucket attrs, license note
  images/               # git-ignored if copyrighted; fetched by script from manifest
  gt/                   # one JSON per image (schema above)
  guidelines.md         # annotation rules
  runners/              # one adapter per system → common output JSON
  evaluate.py           # metrics + per-bucket report
  results/              # CSV + short markdown summary → feeds an ADR
```

## 7. Steps and rough effort

1. Write the annotation guidelines and GT schema: 0.5 day
2. Collect and select frames, build the manifest: 1 day
3. Import external subsets (OmniDocBench slides, LectureVideoDB, M3AV) and convert to our schema: 0.5–1 day
4. Pre-label, then human-correct and cross-check: 2–3 days, split across the team
5. Write runners for A–E + `evaluate.py`: 1–2 days
6. Run, write the results summary + ADR: 0.5 day

## 8. Open questions for the team

- Is a GPU (even Colab) acceptable for the production pipeline, or must it be CPU-only? This decides between C and D.
- Do we need formulas as **LaTeX** (exact display or search), or is **searchable approximate text** enough? This decides whether a formula model is needed at all.
- Do we have consent to use our own course recordings in the benchmark?
