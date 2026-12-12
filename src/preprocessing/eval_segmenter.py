"""Score detect_slides against LPM manual slide boundaries (±tol seconds).

Usage: python -m src.preprocessing.eval_segmenter LPM_raw_video_links.csv DATA_DIR [--n 5]
DATA_DIR holds videos as {speaker}/unordered/{video_id}/{video_id}.mp4 (lpm_trial layout).
"""
import argparse
import csv
import time
from pathlib import Path

from src.preprocessing.pipeline import detect_slides


def match(pred, gold, tol):
    used, hits = set(), 0
    for p in pred:
        cands = [i for i, g in enumerate(gold) if i not in used and abs(p - g) <= tol]
        if cands:
            used.add(min(cands, key=lambda i: abs(p - gold[i])))
            hits += 1
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("data_dir")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--tol", type=float, default=3.0)
    ap.add_argument("--threshold", type=float, default=8.0)
    args = ap.parse_args()

    rows = list(csv.DictReader(open(args.csv, encoding="utf-8")))[:args.n]
    tp = np_ = ng = 0
    print(f"{'video':<14}{'LPM':>5}{'auto':>6}{'hits':>6}{'prec':>7}{'recall':>8}{'sec':>7}")
    for r in rows:
        vid = r["video_id"].replace(".mp4", "")
        gold = [float(x) for x in r["Answer.startTimeList"].split("|")[1:]]
        t0 = time.time()
        pred, *_ = detect_slides(Path(args.data_dir) / r["speaker"] / "unordered" / vid / f"{vid}.mp4",
                                 threshold=args.threshold)
        hits = match(pred, gold, args.tol)
        tp, np_, ng = tp + hits, np_ + len(pred), ng + len(gold)
        print(f"{vid:<14}{len(gold):>5}{len(pred):>6}{hits:>6}{hits / max(1, len(pred)):>7.2f}"
              f"{hits / max(1, len(gold)):>8.2f}{time.time() - t0:>7.1f}")
    p, rc = tp / max(1, np_), tp / max(1, ng)
    print(f"TOTAL precision={p:.2f} recall={rc:.2f} F1={2 * p * rc / max(1e-9, p + rc):.2f}")


if __name__ == "__main__":
    main()
