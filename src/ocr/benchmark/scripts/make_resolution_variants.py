"""Generate resolution variants of the 50 clean benchmark images for the resolution experiment.

Creates 4 new variants per clean image (res1080, res720, res480, res240) using only
bilinear resize — no perspective, blur, or JPEG compression — to isolate the
resolution variable.

Usage: python scripts/make_resolution_variants.py
"""
import csv
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA_DIR, IMAGE_DIR, MANIFEST, MANIFEST_FIELDS  # noqa: E402

HEIGHTS = [1080, 720, 480, 240]


def main():
    # Read existing manifest
    with open(MANIFEST, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    clean_rows = [r for r in rows if r["variant"] == "clean"]
    print(f"Found {len(clean_rows)} clean images")

    # Remove any previous resolution variants (idempotent)
    variant_names = {f"res{h}" for h in HEIGHTS}
    rows = [r for r in rows if r["variant"] not in variant_names]

    new_rows = []
    for r in clean_rows:
        src_path = DATA_DIR / r["image"]
        img = Image.open(src_path).convert("RGB")
        orig_w, orig_h = img.size

        for target_h in HEIGHTS:
            if target_h >= orig_h:
                # Skip if target is >= original (no downscale needed)
                continue
            variant = f"res{target_h}"
            scale = target_h / orig_h
            target_w = round(orig_w * scale)

            resized = img.resize((target_w, target_h), Image.BILINEAR)
            out_name = f"{r['gt_id']}__{variant}.png"
            out_path = IMAGE_DIR / out_name
            resized.save(out_path, "PNG")

            new_rows.append({
                **r,
                "id": f"{r['gt_id']}__{variant}",
                "variant": variant,
                "image": f"images/{out_name}",
            })

    # Write updated manifest
    with open(MANIFEST, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        w.writerows(rows + new_rows)

    print(f"Created {len(new_rows)} resolution variants across {len(HEIGHTS)} levels")
    for h in HEIGHTS:
        count = sum(1 for r in new_rows if r["variant"] == f"res{h}")
        print(f"  res{h}: {count} images")
    print(f"Manifest now has {len(rows) + len(new_rows)} entries")


if __name__ == "__main__":
    main()
