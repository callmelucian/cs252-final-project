"""Dry-run kaggle_gpu.ipynb locally: executes its code cells in order in one namespace (like a
kernel) in test mode, i.e. CPU, 3 images per job, tiny random-weight models, no Kaggle services.
Catches setup, path, argument and watchdog bugs before they cost Kaggle quota.

Usage (from the benchmark folder, in an env with torch + transformers>=5):
  python scripts/test_notebook.py --work SCRATCH_DIR --models '{"f1": "TINY_F1", "f5": "TINY_F5"}'
Tiny models: build with a random-init copy of each model's config (see the README).
"""
import argparse
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
ap.add_argument("--models", required=True, help='JSON map, e.g. {"f1": "path", "f5": "path"}')
args = ap.parse_args()

os.environ.update(OCR_NB_TEST="1", OCR_NB_WORK=args.work, OCR_NB_MODELS=args.models, OCR_NB_SRC=str(ROOT))
Path(args.work).mkdir(parents=True, exist_ok=True)
nb = json.loads((ROOT / "kaggle_gpu.ipynb").read_text(encoding="utf-8"))
ns = {"__name__": "__main__"}
cwd = os.getcwd()
try:
    for i, cell in enumerate(c for c in nb["cells"] if c["cell_type"] == "code"):
        print(f"\n######## cell {i + 1} ########", flush=True)
        exec(compile("".join(cell["source"]), f"<cell {i + 1}>", "exec"), ns)
finally:
    os.chdir(cwd)
print("\nNOTEBOOK DRY RUN OK")
