"""Generate the figures used by slides.tex.

Run from this folder:  python make_figures.py
Needs Pillow and the OCR benchmark images in
../../cs252-final-project/src/ocr/benchmark/data/images
"""
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent / "cs252-final-project"
BENCH = REPO / "src" / "ocr" / "benchmark" / "data" / "images"
FAIL = REPO / "docs" / "Failure cases"
OUT = HERE / "figures"
OUT.mkdir(exist_ok=True)

# ---------- Slide 20: one benchmark frame at 5 resolutions ----------
FRAME = "odb_formula_001"
VARIANTS = [("", "Original"), ("__res1080", "1080p"), ("__res720", "720p"),
            ("__res480", "480p"), ("__res240", "240p")]
CROP = (0.262, 0.84, 0.618, 0.915)  # formula "C(x,y) = x^4 + y^3 + xy"
TILE_W = 600

for suffix, label in VARIANTS:
    src = BENCH / f"{FRAME}{suffix}.png"
    im = Image.open(src).convert("RGB")
    w, h = im.size
    box = (int(CROP[0] * w), int(CROP[1] * h), int(CROP[2] * w), int(CROP[3] * h))
    crop = im.crop(box)
    tile_h = round(TILE_W * crop.height / crop.width)
    crop.resize((TILE_W, tile_h), Image.NEAREST).save(OUT / f"res_{label}.png")
    print(f"{label:9s} {w}x{h}  {os.path.getsize(src) / 1024:.0f} KB")

# ---------- Slide 21: one glyph rendered at decreasing resolution ----------
FONT = "C:/Windows/Fonts/times.ttf"
BIG = 256
font = ImageFont.truetype(FONT, int(BIG * 0.95))
glyph = Image.new("L", (BIG, BIG), 255)
d = ImageDraw.Draw(glyph)
l, t, r, b = d.textbbox((0, 0), "a", font=font)
d.text(((BIG - (r - l)) / 2 - l, (BIG - (b - t)) / 2 - t), "a", font=font, fill=0)
for px in (64, 16, 8):
    small = glyph.resize((px, px), Image.BOX)
    small.resize((BIG, BIG), Image.NEAREST).save(OUT / f"glyph_{px}.png")

# ---------- Slides 3-4: reuse failure screenshots from the proposal ----------
for sub, name in [("YouTube Ask Gemini", "fail-01.jpeg"),
                  ("YouTube Ask Gemini", "fail-02.jpeg"),
                  ("Twelve Labs Search", "fail-01.jpeg"),
                  ("Twelve Labs Search", "fail-02.jpeg")]:
    tag = "gemini" if "Gemini" in sub else "twelvelabs"
    im = Image.open(FAIL / sub / name).convert("RGB")
    im.thumbnail((1280, 1280), Image.LANCZOS)   # ~400 ppi on the slide; keeps PDF < 2 MB
    im.save(OUT / f"{tag}-{name}", quality=82, optimize=True)

# ---------- Slides 2-3: lecture frames from the benchmark set ----------
# Letterboxed to 16:9 on black so they read as video frames.
LECTURE = {
    "popular": ["odb_formula_004", "odb_formula_026", "odb_text_038"],
    "lecture": ["odb_formula_001", "odb_formula_003", "odb_formula_007",
                "odb_formula_011", "odb_formula_018", "odb_formula_020",
                "odb_text_037", "odb_text_042", "odb_text_047"],
}
# Sized for how big they appear: "popular" ~4.4 cm wide, "lecture" thumbs 1.45 cm.
SIZE = {"popular": (800, 450), "lecture": (480, 270)}
(OUT / "motivation").mkdir(exist_ok=True)
for prefix, ids in LECTURE.items():
    fw, fh = SIZE[prefix]
    for i, pid in enumerate(ids, 1):
        im = Image.open(BENCH / f"{pid}.png").convert("RGB")
        im.thumbnail((fw, fh), Image.LANCZOS)
        frame = Image.new("RGB", (fw, fh), "black")
        frame.paste(im, ((fw - im.width) // 2, (fh - im.height) // 2))
        frame.save(OUT / "motivation" / f"{prefix}-{i}.jpg", quality=82, optimize=True)

# ---------- Slide 3: general-purpose photos (Unsplash, gathered by hand) ----------
# Center-cropped to 16:9 and shrunk so the PDF stays small.
Image.MAX_IMAGE_PIXELS = None          # our own large photos, not untrusted input
GENERAL = OUT / "general purpose image"
for i, src in enumerate(sorted(GENERAL.glob("*.jpg")), 1):
    im = Image.open(src).convert("RGB")
    w, h = im.size
    ch = min(h, round(w * 9 / 16))
    cw = round(ch * 16 / 9)
    im = im.crop(((w - cw) // 2, (h - ch) // 2, (w - cw) // 2 + cw, (h - ch) // 2 + ch))
    im.resize((480, 270), Image.LANCZOS).save(OUT / "motivation" / f"general-{i}.jpg",
                                              quality=82, optimize=True)

print("done ->", OUT)
