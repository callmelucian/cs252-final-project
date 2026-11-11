"""Stage 1 of the offline (VLM) track: page layout with PP-DocLayoutV3 on CPU.

Runs in the Paddle CPU environment (the local `.venv`), so the Kaggle GPU job never needs
Paddle. Writes one JSON per image to layout/<id>.json:
  {"id", "width", "height", "seconds", "boxes": [{"label", "score", "box": [x1, y1, x2, y2]}]}
Boxes are kept in the model's reading order when it gives one, otherwise top-to-bottom.

Usage:
  python runners/layout.py                 # every image in manifest.csv
  python runners/layout.py --images DIR    # every image in a folder (corpus keyframes)
"""
import argparse
import csv
import sys
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA_DIR, MANIFEST, ROOT, save_json  # noqa: E402

LAYOUT_DIR = ROOT / "layout"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", help="folder of images instead of manifest.csv")
    ap.add_argument("--out", default=str(LAYOUT_DIR))
    ap.add_argument("--model", default="PP-DocLayoutV3")
    ap.add_argument("--threshold", type=float, default=0.3)
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    if args.images:
        paths = {p.stem: p for p in sorted(Path(args.images).iterdir())
                 if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")}
    else:
        with open(MANIFEST, encoding="utf-8") as f:
            paths = {r["id"]: DATA_DIR / r["image"] for r in csv.DictReader(f)}
    items = list(paths.items())[:args.limit] if args.limit else list(paths.items())
    out = Path(args.out)
    todo = [(i, p) for i, p in items if not (out / f"{i}.json").exists()]
    print(f"layout: {len(todo)} of {len(items)} images to run", flush=True)
    if not todo:
        return

    from paddleocr import LayoutDetection
    model = LayoutDetection(model_name=args.model, device="cpu")
    for n, (img_id, path) in enumerate(todo, 1):
        t = time.perf_counter()
        res = model.predict(str(path), threshold=args.threshold)[0].json["res"]
        secs = time.perf_counter() - t
        boxes = [{"label": b["label"], "score": round(float(b["score"]), 3),
                  "box": [round(float(v)) for v in b["coordinate"]],
                  **({"order": b["order"]} if b.get("order") is not None else {})}
                 for b in res["boxes"]]
        if all("order" in b for b in boxes):
            boxes.sort(key=lambda b: b["order"])
        else:
            boxes.sort(key=lambda b: (b["box"][1], b["box"][0]))
        w, h = Image.open(path).size
        save_json({"id": img_id, "width": w, "height": h, "seconds": round(secs, 3), "boxes": boxes},
                  out / f"{img_id}.json")
        print(f"[{n}/{len(todo)}] {img_id}  {len(boxes)} boxes  {secs:.2f}s", flush=True)


if __name__ == "__main__":
    main()
