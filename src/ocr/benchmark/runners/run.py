"""Run one OCR system over every image in manifest.csv and save predictions.

Usage:
  python runners/run.py --system ppocrv6        [--device cpu] [--limit N] [--variant clean]
  python runners/run.py --system ppstructurev3  [--device cpu]
  python runners/run.py --system ppstructurev3_m / ppstructurev3_l             (B with M / L formula model)
  (paddleocr_vl / chandra are kept for reference; the GPU track now uses runners/run_vl.py)

Output: results/<system>/preds/<image id>.json and results/<system>/run_info.json.
Images that already have a prediction are skipped, so an interrupted run can be resumed.
"""
import argparse
import csv
import glob
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA_DIR, MANIFEST, RESULTS_DIR, save_json, split_math, strip_markup  # noqa: E402

V6_DET, V6_REC = "PP-OCRv6_small_det", "PP-OCRv6_small_rec"


def markdown_of(res):
    md = res.markdown
    return md.get("markdown_texts", "") if isinstance(md, dict) else str(md)


class PPOCRv6:
    """A: PP-OCRv6 small det + rec, text only."""
    def __init__(self, device):
        from paddleocr import PaddleOCR
        self.ocr = PaddleOCR(text_detection_model_name=V6_DET, text_recognition_model_name=V6_REC,
                             use_doc_orientation_classify=False, use_doc_unwarping=False,
                             use_textline_orientation=False, device=device)

    def __call__(self, path):
        res = self.ocr.predict(path)[0]
        return "\n".join(res.json["res"]["rec_texts"])


class PPStructureV3:
    """B: PP-OCRv6 small + layout detection + PP-FormulaNet_plus-<size> for formulas."""
    formula_model = "PP-FormulaNet_plus-S"

    def __init__(self, device):
        from paddleocr import PPStructureV3 as P
        self.p = P(text_detection_model_name=V6_DET, text_recognition_model_name=V6_REC,
                   formula_recognition_model_name=self.formula_model,
                   use_doc_orientation_classify=False, use_doc_unwarping=False,
                   use_textline_orientation=False, use_seal_recognition=False,
                   use_chart_recognition=False, device=device)

    def __call__(self, path):
        return markdown_of(self.p.predict(path)[0])


class PPStructureV3M(PPStructureV3):
    """B-M: as B, with the medium formula recognizer."""
    formula_model = "PP-FormulaNet_plus-M"


class PPStructureV3L(PPStructureV3):
    """B-L: as B, with the large formula recognizer (PP-StructureV3's default)."""
    formula_model = "PP-FormulaNet_plus-L"


class PaddleOCRVL:
    """C: PaddleOCR-VL-1.6 (GPU tier)."""
    def __init__(self, device):
        from paddleocr import PaddleOCRVL as P
        self.p = P(device=device)

    def __call__(self, path):
        return markdown_of(self.p.predict(path)[0])


class Chandra:
    """D: Chandra OCR 2 via its CLI (HF backend). Reference only; needs `pip install chandra-ocr[hf]`.

    The CLI loads the 5B model on every call, so all images go through one call (`batch`) and
    the per-image time is the total divided by the image count.
    """
    def __init__(self, device):
        pass

    def batch(self, paths):
        with tempfile.TemporaryDirectory() as inp, tempfile.TemporaryDirectory() as out:
            for p in paths:
                shutil.copy(p, inp)
            t = time.perf_counter()
            subprocess.run(["chandra", inp, out, "--method", "hf", "--no-images",
                            "--include-headers-footers"], check=True)
            secs = (time.perf_counter() - t) / len(paths)
            mds = {}
            for p in paths:
                found = glob.glob(os.path.join(out, "**", Path(p).stem + ".md"), recursive=True)
                mds[p] = Path(found[0]).read_text(encoding="utf-8") if found else ""
            return mds, secs


SYSTEMS = {"ppocrv6": PPOCRv6, "ppstructurev3": PPStructureV3,
           "ppstructurev3_m": PPStructureV3M, "ppstructurev3_l": PPStructureV3L,
           "paddleocr_vl": PaddleOCRVL, "chandra": Chandra}


class PeakRSS(threading.Thread):
    """Samples this process's resident memory (incl. children) every 50 ms."""
    def __init__(self):
        super().__init__(daemon=True)
        self.peak, self._done = 0, threading.Event()

    def run(self):
        proc = psutil.Process()
        while not self._done.is_set():
            try:
                rss = proc.memory_info().rss + sum(c.memory_info().rss for c in proc.children(True))
            except psutil.Error:
                rss = 0
            self.peak = max(self.peak, rss)
            time.sleep(0.05)

    def stop(self):
        self._done.set()


def gpu_peak_mb():
    try:
        import paddle
        if paddle.device.is_compiled_with_cuda():
            return round(paddle.device.cuda.max_memory_reserved() / 2**20)
    except Exception:
        pass
    try:
        import torch
        if torch.cuda.is_available():
            return round(torch.cuda.max_memory_reserved() / 2**20)
    except Exception:
        pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True, choices=SYSTEMS)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--variant", help="only run images of this variant (e.g. clean, video480)")
    ap.add_argument("--limit", type=int, help="only the first N images (smoke test)")
    ap.add_argument("--shard", default="0/1",
                    help="i/n: run every n-th image starting at i, e.g. 0/2 and 1/2 on two GPUs")
    args = ap.parse_args()
    shard_i, shard_n = map(int, args.shard.split("/"))

    with open(MANIFEST, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if not args.variant or r["variant"] == args.variant]
    rows = rows[:args.limit] if args.limit else rows
    rows = rows[shard_i::shard_n]
    out_dir = RESULTS_DIR / args.system
    todo = [r for r in rows if not (out_dir / "preds" / f"{r['id']}.json").exists()]
    print(f"{args.system} [shard {args.shard}]: {len(todo)} of {len(rows)} images to run")
    if not todo:
        return

    mem = PeakRSS()
    mem.start()
    t0 = time.perf_counter()
    model = SYSTEMS[args.system](args.device)
    load_s = time.perf_counter() - t0
    if hasattr(model, "batch"):
        raws, batch_secs = model.batch([str(DATA_DIR / r["image"]) for r in todo])
    else:
        model(str(DATA_DIR / todo[0]["image"]))  # warm-up, not timed

    for i, r in enumerate(todo, 1):
        path = str(DATA_DIR / r["image"])
        if hasattr(model, "batch"):
            raw, secs = raws[path], batch_secs
        else:
            t = time.perf_counter()
            raw = model(path)
            secs = time.perf_counter() - t
        text, formulas = split_math(raw)
        save_json({"id": r["id"], "text": strip_markup(text), "formulas": formulas,
                   "raw": raw, "seconds": round(secs, 3)}, out_dir / "preds" / f"{r['id']}.json")
        print(f"[{i}/{len(todo)}] {r['id']}  {secs:.2f}s")

    mem.stop()
    save_json({"system": args.system, "device": args.device, "load_seconds": round(load_s, 1),
               "peak_rss_mb": round(mem.peak / 2**20), "peak_gpu_mb": gpu_peak_mb(),
               "cpu": platform.processor(), "cores": psutil.cpu_count(logical=False),
               "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
               "python": platform.python_version(), "shard": args.shard},
              out_dir / ("run_info.json" if shard_n == 1 else f"run_info_shard{shard_i}.json"))


if __name__ == "__main__":
    main()
