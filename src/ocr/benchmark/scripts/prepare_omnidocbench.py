"""Select English slide pages from OmniDocBench, download their images and convert the GT.

Usage: python scripts/prepare_omnidocbench.py [--formula 35] [--text 15] [--seed 252]
"""
import argparse
import csv
import random
import shutil
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import (GT_DIR, IMAGE_DIR, MANIFEST, MANIFEST_FIELDS, load_json, save_json,  # noqa: E402
                    split_math, strip_markup, words)

REPO = "opendatalab/OmniDocBench"
LICENSE = "OmniDocBench: research use only, no commercial use"
# Blocks that carry no readable slide text (or are excluded by OmniDocBench's own eval).
SKIP = {"figure", "abandon", "page_number", "text_mask", "chart_mask", "table_mask",
        "unknown_mask", "need_mask"}


def block_text(b):
    if b.get("text"):
        return b["text"]
    return " ".join(c.get("text", "") for c in b.get("merge_list", []))


def convert(page):
    """OmniDocBench page -> our GT schema."""
    text_parts, formulas, has_table = [], [], False
    for b in sorted(page["layout_dets"], key=lambda b: b.get("order") or 0):
        cat = b["category_type"]
        if b.get("ignore") or cat in SKIP:
            continue
        if cat == "equation_isolated":
            formulas.append(b["latex"].strip().strip("$").strip())
        elif cat == "table":
            has_table = True
            text_parts.append(strip_markup(b.get("html", "")))
        else:
            plain, inline = split_math(block_text(b))
            text_parts.append(plain)
            formulas.extend(inline)
    content = "formula" if formulas else ("table" if has_table else "text")
    return {"text": "\n".join(t.strip() for t in text_parts if t.strip()),
            "formulas": [f for f in formulas if f],
            "content": content}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--formula", type=int, default=35)
    ap.add_argument("--text", type=int, default=15)
    ap.add_argument("--min-words", type=int, default=20,
                    help="minimum words for a non-formula slide to count as academic text")
    ap.add_argument("--seed", type=int, default=252)
    args = ap.parse_args()

    pages = load_json(hf_hub_download(REPO, "OmniDocBench.json", repo_type="dataset"))
    slides = [p for p in pages
              if p["page_info"]["page_attribute"].get("data_source") == "PPT2PDF"
              and p["page_info"]["page_attribute"].get("language") == "english"]
    converted = [(p, convert(p)) for p in slides]
    with_f = [x for x in converted if x[1]["formulas"]]
    without_f = [x for x in converted if not x[1]["formulas"] and len(words(x[1]["text"])) >= args.min_words]
    print(f"English slides: {len(slides)} | with formulas: {len(with_f)} | text-only (>= {args.min_words} words): {len(without_f)}")

    rng = random.Random(args.seed)
    picked = rng.sample(with_f, min(args.formula, len(with_f))) + rng.sample(without_f, min(args.text, len(without_f)))

    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    GT_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, (page, gt) in enumerate(picked, 1):
        src = page["page_info"]["image_path"]
        gid = f"odb_{gt['content']}_{i:03d}"
        ext = Path(src).suffix.lower()
        img = IMAGE_DIR / f"{gid}{ext}"
        if not img.exists():
            shutil.copy(hf_hub_download(REPO, f"images/{src}", repo_type="dataset"), img)
        save_json({"id": gid,
                   "source": {"dataset": "OmniDocBench", "image_path": src, "license": LICENSE},
                   "attrs": {"lang": "en", "content": gt["content"]},
                   "text": gt["text"], "formulas": gt["formulas"]}, GT_DIR / f"{gid}.json")
        rows.append({"id": gid, "gt_id": gid, "image": img.relative_to(IMAGE_DIR.parent).as_posix(),
                     "variant": "clean", "source": "OmniDocBench", "source_path": src,
                     "lang": "en", "content": gt["content"], "license": LICENSE})

    with open(MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} GT files to {GT_DIR} and {MANIFEST}")


if __name__ == "__main__":
    main()
