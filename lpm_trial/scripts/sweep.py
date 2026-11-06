"""Re-threshold saved PySceneDetect metrics without decoding the video again.

Mimics ContentDetector: cut where content_val >= threshold, with at least
`min_len` seconds since the previous cut. Prints precision/recall against
LPM's manual boundaries for each threshold.
"""
import csv

from common import lecture_dir, load_videos
from evaluate import match

THRESHOLDS = [2, 4, 6, 8, 10, 15, 20, 27]
MIN_LEN = 2.0  # seconds; a slide shorter than this is not a real slide
TOL = 3.0


def load_metrics(path):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        h, m, s = r["Timecode"].split(":")
        out.append((int(h) * 3600 + int(m) * 60 + float(s), float(r["content_val"])))
    return out


def cuts(metrics, thr):
    res, last = [], -1e9
    for t, val in metrics:
        if val >= thr and t - last >= MIN_LEN:
            res.append(t)
            last = t
    return res


def main():
    data = [(v, load_metrics(lecture_dir(v) / f"{v['video_id']}.stats.csv"))
            for v in load_videos()]
    print(f"{'thr':>4} " + " ".join(f"{v['video_id'][:6]:>14}" for v, _ in data)
          + f"{'F1 total':>10}")
    for thr in THRESHOLDS:
        cells, tp, np_, ng = [], 0, 0, 0
        for v, m in data:
            pred = cuts(m, thr)
            hits = match(pred, v["lpm_starts"], TOL)
            tp, np_, ng = tp + hits, np_ + len(pred), ng + len(v["lpm_starts"])
            cells.append(f"{len(pred):>4}/{len(v['lpm_starts']):<3}r{hits / len(v['lpm_starts']):.2f}")
        p, r = tp / np_, tp / ng
        print(f"{thr:>4} " + " ".join(f"{c:>14}" for c in cells)
              + f"{2 * p * r / (p + r):>10.2f}  (P={p:.2f} R={r:.2f})")


if __name__ == "__main__":
    main()
