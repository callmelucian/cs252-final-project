"""Step 5: compare automatic slide boundaries with LPM's manual ones.

A detected boundary is a hit if it lies within `tol` seconds of a manual
boundary (each manual boundary can be matched once).
"""
import argparse

from common import lecture_dir, load_videos


def match(pred, gold, tol):
    used = set()
    hits = 0
    for p in pred:
        best = None
        for i, g in enumerate(gold):
            if i not in used and abs(p - g) <= tol and (
                    best is None or abs(p - g) < abs(p - gold[best])):
                best = i
        if best is not None:
            used.add(best)
            hits += 1
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tol", type=float, default=3.0)
    args = ap.parse_args()

    print(f"{'video':<14}{'LPM':>5}{'auto':>6}{'hits':>6}{'prec':>7}{'recall':>8}")
    for v in load_videos():
        seg = lecture_dir(v) / "segments.txt"
        if not seg.exists():
            continue
        pred = [float(x) for x in seg.read_text(encoding="utf-8").split("|")[1:] if x]
        gold = v["lpm_starts"]
        hits = match(pred, gold, args.tol)
        prec = hits / len(pred) if pred else 0.0
        rec = hits / len(gold) if gold else 0.0
        print(f"{v['video_id']:<14}{len(gold):>5}{len(pred):>6}{hits:>6}"
              f"{prec:>7.2f}{rec:>8.2f}")


if __name__ == "__main__":
    main()
