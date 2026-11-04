# OCR quality check

A small quality check of existing OCR models on English lecture slides with academic text and LaTeX formulas. The plan is in `../benchmark-plan.md`.

- **Data:** 50 English slide pages from OmniDocBench (`PPT2PDF`) with existing ground truth: 35 with formulas and 15 text-only. Each page also has a video-like copy (480p, slight perspective, blur, JPEG q35), so there are 100 images in total.
- **Systems:**

| ID | `--system` | Tier | What |
|---|---|---|---|
| A | `ppocrv6` | CPU | PP-OCRv6 small, text only |
| B | `ppstructurev3` | CPU | PP-OCRv6 small + layout + PP-FormulaNet_plus-S |
| C | `paddleocr_vl` | GPU (Kaggle 2x T4) | PaddleOCR-VL-1.6 |
| D | `chandra` | GPU (Kaggle, optional) | Chandra OCR 2, reference |

## Run (CPU tier, Windows)

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python scripts/prepare_omnidocbench.py   # downloads ~50 images + GT from Hugging Face
.venv/Scripts/python scripts/degrade.py                # adds the video480 copies
.venv/Scripts/python runners/run.py --system ppocrv6 --device cpu
.venv/Scripts/python runners/run.py --system ppstructurev3 --device cpu
.venv/Scripts/python evaluate.py                       # -> results/report.md
```

Use `--limit 3` on `run.py` for a smoke test. Runs resume where they stopped.

## Run (GPU tier)

Import `kaggle_gpu.ipynb` into Kaggle and set **Accelerator → GPU T4 x2** and **Internet → On**. The notebook clones this (private) repo using a GitHub token stored as the Kaggle secret `GITHUB_TOKEN` (Add-ons → Secrets). Alternatively, set `REPO = None` and upload this folder as a Kaggle Dataset. Then *Run All*. Both T4s run at once: PaddleOCR-VL is split across them (`--shard 0/2`, `--shard 1/2`), or, with `RUN_CHANDRA = True`, PaddleOCR-VL runs on GPU 0 and Chandra on GPU 1. Download `gpu_results.zip` from the Output tab, unzip it here, then run `evaluate.py` again.

The notebook installs PaddlePaddle into its own venv (`/kaggle/working/pdenv`). Kaggle's PyTorch is a CUDA 13 build, and `paddlepaddle-gpu` brings a CUDA 12 NCCL that breaks it (`undefined symbol: ncclCommWindowDeregister`) when both share one environment. Chandra runs on Kaggle's own Python.

## Layout

| Path | Content |
|---|---|
| `common.py` | Paths, I/O, text/LaTeX normalization |
| `scripts/` | `prepare_omnidocbench.py`, `degrade.py` |
| `runners/run.py` | One adapter per system → `results/<system>/preds/*.json` |
| `evaluate.py` | CER, bag-of-words F1, formula similarity, latency → `results/report.md` |
| `gt/`, `manifest.csv` | Converted ground truth (committed) |
| `data/` | Images (git-ignored, re-downloadable) |

## Caveats

- OmniDocBench is **research use only**.
- Its slides are rendered PDF pages, not real video frames. The `video480` copies only simulate capture quality.
- Formula similarity is a token edit distance on normalized LaTeX, not a rendering-based metric. Each image's score is weighted by formula length. Treat small differences between systems as noise.
- The ground truth skips text inside figures (chart axes, legends), but OCR reads it. This lowers precision, BoW F1 and CER for every system, and most of all for text-only system A, because it also outputs formulas as plain text. Compare systems by **BoW F1** and **formula similarity** rather than by absolute CER.
- `paddlepaddle` is pinned to 3.2.2: 3.3.x crashes on Windows CPU with a oneDNN error.
