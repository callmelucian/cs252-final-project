"""Score every system in results/ against gt/ and write results/report.md.

Metrics (per image, then averaged):
  CER          character error rate on normalized text (formulas removed from both sides)
  BoW F1       bag-of-words F1, independent of reading order
  Formula sim  1 - normalized edit distance on LaTeX tokens; each GT formula is matched to
               its best unused predicted formula, unmatched GT formulas score 0
  s/img        median and p95 seconds per image
Usage: python evaluate.py
"""
import csv
import statistics
from collections import Counter, defaultdict

from rapidfuzz.distance import Levenshtein

from common import GT_DIR, MANIFEST, RESULTS_DIR, is_trivial_formula, latex_tokens, load_json, norm_text, words


def cer(ref, hyp):
    ref, hyp = norm_text(ref), norm_text(hyp)
    return Levenshtein.distance(ref, hyp) / max(len(ref), 1)


def bow_f1(ref, hyp):
    r, h = Counter(words(ref)), Counter(words(hyp))
    hit = sum((r & h).values())
    if not r and not h:
        return 1.0
    p, rc = hit / max(sum(h.values()), 1), hit / max(sum(r.values()), 1)
    return 2 * p * rc / (p + rc) if p + rc else 0.0


def formula_sim(gt_formulas, pred_formulas):
    """Greedy best-match, longest GT formula first, averaged weighted by GT token count
    (a missed one-letter inline formula like `$x$` should not weigh as much as a derivation).
    Returns None when the image has no GT formulas."""
    gts = sorted((latex_tokens(f) for f in gt_formulas if not is_trivial_formula(f)), key=len, reverse=True)
    if not gts:
        return None
    pool = [latex_tokens(f) for f in pred_formulas]
    scores = []
    for gt in gts:
        best, best_i = 0.0, None
        for i, p in enumerate(pool):
            if p is None:
                continue
            s = 1 - Levenshtein.normalized_distance(gt, p)
            if s > best:
                best, best_i = s, i
        if best_i is not None:
            pool[best_i] = None
        scores.append(best * len(gt))
    return sum(scores) / sum(map(len, gts))


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def p95(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(0.95 * (len(xs) - 1)))] if xs else None


def fmt(x, pct=False):
    if x is None:
        return "–"
    return f"{100 * x:.1f}" if pct else f"{x:.2f}"


def run_info(sysname):
    """run_info.json, or the per-GPU run_info_shard*.json files merged (peak = max over shards)."""
    infos = [load_json(p) for p in sorted((RESULTS_DIR / sysname).glob("run_info*.json"))]
    if not infos:
        return {}
    peak = lambda k: max((i[k] for i in infos if i.get(k) is not None), default=None)
    return {**infos[0], "peak_rss_mb": peak("peak_rss_mb"), "peak_gpu_mb": peak("peak_gpu_mb")}


def main():
    with open(MANIFEST, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    gts = {r["gt_id"]: load_json(GT_DIR / f"{r['gt_id']}.json") for r in rows}
    systems = sorted(p.name for p in RESULTS_DIR.iterdir() if (p / "preds").is_dir()) if RESULTS_DIR.exists() else []

    per_image = []   # one dict per (system, image)
    for sysname in systems:
        for r in rows:
            pf = RESULTS_DIR / sysname / "preds" / f"{r['id']}.json"
            if not pf.exists():
                continue
            gt, pred = gts[r["gt_id"]], load_json(pf)
            per_image.append({"system": sysname, "id": r["id"], "variant": r["variant"],
                              "content": r["content"],
                              "cer": cer(gt["text"], pred["text"]),
                              "bow_f1": bow_f1(gt["text"], pred["text"]),
                              "formula": formula_sim(gt["formulas"], pred["formulas"]),
                              "seconds": pred["seconds"]})

    RESULTS_DIR.mkdir(exist_ok=True)
    with open(RESULTS_DIR / "per_image.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["system", "id", "variant", "content", "cer", "bow_f1", "formula", "seconds"])
        w.writeheader()
        w.writerows(per_image)

    groups = defaultdict(list)
    for x in per_image:
        groups[(x["system"], "all")].append(x)
        groups[(x["system"], x["variant"])].append(x)

    lines = ["# OCR quality check results", "",
             f"Images in manifest: {len(rows)} ({len(gts)} unique GT pages). "
             "CER: lower is better. BoW F1 and formula similarity: higher is better (%).", "",
             "| System | Subset | n | CER | BoW F1 | Formula sim | s/img (p50) | s/img (p95) | Peak RAM MB | Peak GPU MB |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for (sysname, subset), xs in sorted(groups.items()):
        info = run_info(sysname)
        secs = [x["seconds"] for x in xs]
        lines.append(f"| {sysname} | {subset} | {len(xs)} | {fmt(mean(x['cer'] for x in xs))} "
                     f"| {fmt(mean(x['bow_f1'] for x in xs), True)} | {fmt(mean(x['formula'] for x in xs), True)} "
                     f"| {fmt(statistics.median(secs))} | {fmt(p95(secs))} "
                     f"| {info.get('peak_rss_mb', '–')} | {info.get('peak_gpu_mb') or '–'} |")
    (RESULTS_DIR / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
