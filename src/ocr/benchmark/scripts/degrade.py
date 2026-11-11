"""Make a video-like copy of every clean image: downscale, slight perspective, blur, JPEG.

The GT stays valid, so each copy reuses its clean image's GT (gt_id).
Usage: python scripts/degrade.py [--height 480] [--quality 35] [--seed 252]
"""
import argparse
import csv
import random
import sys
from pathlib import Path

from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA_DIR, IMAGE_DIR, MANIFEST, MANIFEST_FIELDS  # noqa: E402


def perspective_coeffs(src, dst):
    """Coefficients for PIL's PERSPECTIVE transform mapping dst quad -> src quad."""
    import numpy as np
    a = []
    for (x, y), (u, v) in zip(dst, src):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    b = [c for p in src for c in p]
    return np.linalg.solve(np.array(a, float), np.array(b, float)).tolist()


def degrade(img, height, quality, rng, out_path):
    img = img.convert("RGB")
    w, h = img.size
    # Camera-like keystone: shift each corner by up to 2% of the size.
    j = lambda s: rng.uniform(0, 0.02) * s
    dst = [(j(w), j(h)), (w - j(w), j(h)), (w - j(w), h - j(h)), (j(w), h - j(h))]
    img = img.transform((w, h), Image.PERSPECTIVE,
                        perspective_coeffs([(0, 0), (w, 0), (w, h), (0, h)], dst),
                        Image.BICUBIC, fillcolor=(0, 0, 0))
    if h > height:
        img = img.resize((round(w * height / h), height), Image.BILINEAR)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    img.save(out_path, "JPEG", quality=quality)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--quality", type=int, default=35)
    ap.add_argument("--seed", type=int, default=252)
    args = ap.parse_args()
    variant = f"video{args.height}"
    rng = random.Random(args.seed)

    with open(MANIFEST, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["variant"] != variant]
    new = []
    for r in [r for r in rows if r["variant"] == "clean"]:
        out = IMAGE_DIR / f"{r['gt_id']}__{variant}.jpg"
        degrade(Image.open(DATA_DIR / r["image"]), args.height, args.quality, rng, out)
        new.append({**r, "id": f"{r['gt_id']}__{variant}", "variant": variant,
                    "image": out.relative_to(DATA_DIR).as_posix()})

    with open(MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        w.writerows(rows + new)
    print(f"Wrote {len(new)} '{variant}' images")


if __name__ == "__main__":
    main()
