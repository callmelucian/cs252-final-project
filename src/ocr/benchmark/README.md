# OCR quality check

A small quality check of existing OCR models on English lecture slides with academic text and LaTeX formulas. The plan is in `../benchmark-plan.md`.

- **Data:** 50 English slide pages from OmniDocBench (`PPT2PDF`) with existing ground truth: 35 with formulas and 15 text-only. Each page also has a video-like copy (480p, slight perspective, blur, JPEG q35), so there are 100 images in total.
- **Systems:**

| ID | `--system` | Tier | What |
|---|---|---|---|
| A | `ppocrv6` | CPU | PP-OCRv6 small, text only |
| B | `ppstructurev3` | CPU | PP-OCRv6 small + layout + PP-FormulaNet_plus-S |
| B-M / B-L | `ppstructurev3_m` / `ppstructurev3_l` | CPU | as B with PP-FormulaNet_plus-M / -L |
| F1 | `run_vl.py --model f1` | GPU (Kaggle 2x T4) | PaddleOCR-VL-1.6 via transformers |
| F5 | `run_vl.py --model f5` | GPU (Kaggle 2x T4) | SenOCR-Vi (PaddleOCR-VL-1.6 + Vietnamese LoRA) |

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

## Run (GPU tier: offline track, Kaggle 2x T4)

Systems: **F1** PaddleOCR-VL-1.6 and **F5** SenOCR-Vi (its Vietnamese fine-tune), each in two modes. `layout` crops every layout block and sends it with its task prompt (formula / table / OCR), like the official pipeline. `page` sends the whole slide with `OCR:`. Results land in `results/{f1,f5}_{layout,page}`.

There is **no Paddle on Kaggle.** Installing `paddlepaddle-gpu` there broke Kaggle's PyTorch, and the Paddle mirror took ~28 min to download. Instead:

1. **Layout, locally (CPU, Paddle venv):** `.venv/Scripts/python runners/layout.py` writes `layout/<id>.json` (PP-DocLayoutV3, ~10 s/image, < 1 GB RAM). Commit `layout/`.
2. **Recognition, on Kaggle:** `runners/run_vl.py` uses only torch + transformers (Kaggle's own torch 2.11 / CUDA 13, transformers 5.22).

Before pushing, dry-run the notebook locally on CPU with tiny random-weight models (catches path, argument and watchdog bugs; < 1 GB RAM):

```bash
python scripts/build_notebook.py          # regenerates kaggle_gpu.ipynb and syntax-checks every cell
python scripts/test_notebook.py --work SCRATCH --models '{"f1": "TINY_F1", "f5": "TINY_F5"}'
```

On Kaggle: add the dataset **ocr-benchmark-images** and the secret `GITHUB_TOKEN`, set **GPU T4 x2** and **Internet On**, then **Save Version → Save & Run All (Commit)**. It runs headless; there is no need to keep the browser open. The run:
- runs a ~5 min smoke test, which also picks float16 vs float32 and batched vs unbatched by comparing outputs;
- runs one job queue per GPU, with a watchdog that restarts a job whose log stops changing for 15 min;
- stops starting new images after 9 h;
- always scores and zips `gpu_results.zip`.

Unzip it here and run `evaluate.py`.

Safety limits inside `run_vl.py`:
- a token cap per task and a `max_time` per `generate()`;
- a repetition detector;
- a failure on one image is written as an error prediction and the run moves on;
- it stops if the first 3 images all fail.

Corpus mode: `run_vl.py --images DIR --layout-dir DIR --out DIR`.

## Layout

| Path | Content |
|---|---|
| `common.py` | Paths, I/O, text/LaTeX normalization |
| `scripts/` | `prepare_omnidocbench.py`, `degrade.py` |
| `runners/run.py` | CPU systems (Paddle) → `results/<system>/preds/*.json` |
| `runners/layout.py`, `runners/run_vl.py` | Offline track: layout (CPU, Paddle) → VLM recognition (torch only) |
| `layout/` | Precomputed PP-DocLayoutV3 boxes (committed; read on Kaggle) |
| `scripts/build_notebook.py`, `scripts/test_notebook.py` | Generate `kaggle_gpu.ipynb`; dry-run it locally |
| `evaluate.py` | CER, bag-of-words F1, formula similarity, latency → `results/report.md` |
| `gt/`, `manifest.csv` | Converted ground truth (committed) |
| `data/` | Images (git-ignored, re-downloadable) |

## Caveats

- OmniDocBench is **research use only**.
- Its slides are rendered PDF pages, not real video frames. The `video480` copies only simulate capture quality.
- Formula similarity is a token edit distance on normalized LaTeX, not a rendering-based metric. Each image's score is weighted by formula length. Treat small differences between systems as noise.
- The ground truth skips text inside figures (chart axes, legends), but OCR reads it. This lowers precision, BoW F1 and CER for every system, and most of all for text-only system A, because it also outputs formulas as plain text. Compare systems by **BoW F1** and **formula similarity** rather than by absolute CER.
- `paddlepaddle` is pinned to 3.2.2: 3.3.x crashes on Windows CPU with a oneDNN error.
