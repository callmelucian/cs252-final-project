"""Online-track OCR demo (CPU): slide text + LaTeX formulas from an image, a folder or a lecture video.

Demo quality, not the final module. Engine: PP-StructureV3 = PP-OCRv6 small (text) + layout
detection + PP-FormulaNet_plus (formulas), all on CPU.

Python:
    from online_ocr import OnlineOCR
    ocr = OnlineOCR()                       # loads the models once (~20 s)
    page = ocr.image("slide.png")           # {"text", "formulas", "markdown", "seconds"}
    for slide in ocr.video("lecture.mp4"):  # one result per new slide, plus "time_s"
        print(slide["time_s"], slide["text"][:80])

CLI (run with the benchmark venv, which has paddleocr + opencv):
    python online_ocr.py slide.png
    python online_ocr.py lecture.mp4 --every 2 --out slides.json
    python online_ocr.py frames_folder/ --formula-model M
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".avi", ".webm"}
_MATH = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$", re.S)


def split_markdown(md):
    """Markdown from PP-StructureV3 -> (plain text, [LaTeX formulas])."""
    formulas = []

    def grab(m):
        formulas.append((m.group(1) or m.group(2)).strip())
        return " "

    text = _MATH.sub(grab, md)
    text = re.sub(r"<[^>]+>", " ", text)                       # html (image placeholders, tables)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)  # headers
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text, formulas


class OnlineOCR:
    def __init__(self, formula_model="S", device="cpu"):
        from paddleocr import PPStructureV3
        self.engine = PPStructureV3(
            text_detection_model_name="PP-OCRv6_small_det",
            text_recognition_model_name="PP-OCRv6_small_rec",
            formula_recognition_model_name=f"PP-FormulaNet_plus-{formula_model}",
            use_doc_orientation_classify=False, use_doc_unwarping=False,
            use_textline_orientation=False, use_seal_recognition=False,
            use_chart_recognition=False, device=device)

    def image(self, img):
        """img: file path or an RGB/BGR numpy array (H, W, 3)."""
        t = time.perf_counter()
        res = self.engine.predict(str(img) if isinstance(img, (str, Path)) else img)[0]
        md = res.markdown
        md = md.get("markdown_texts", "") if isinstance(md, dict) else str(md)
        text, formulas = split_markdown(md)
        return {"text": text, "formulas": formulas, "markdown": md,
                "seconds": round(time.perf_counter() - t, 2)}

    def video(self, path, every=2.0, change=12.0, max_slides=None):
        """Sample one frame every `every` seconds; OCR it only if it differs from the last OCR'd
        frame (mean pixel change on a 64x36 thumbnail > `change`, on a 0-255 scale)."""
        import cv2
        cap = cv2.VideoCapture(str(path))
        if not cap.isOpened():
            raise FileNotFoundError(f"cannot open video {path}")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        step = max(1, round(fps * every))
        last, n_frame, n_slides = None, 0, 0
        while True:
            ok = cap.grab()
            if not ok:
                break
            if n_frame % step == 0:
                ok, frame = cap.retrieve()
                if ok:
                    thumb = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (64, 36)).astype(np.float32)
                    if last is None or np.abs(thumb - last).mean() > change:
                        last = thumb
                        out = self.image(frame)
                        out["time_s"] = round(n_frame / fps, 1)
                        n_slides += 1
                        yield out
                        if max_slides and n_slides >= max_slides:
                            break
            n_frame += 1
        cap.release()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="image, folder of images, or video")
    ap.add_argument("--formula-model", default="S", choices=["S", "M", "L"], help="S fastest, L most accurate")
    ap.add_argument("--every", type=float, default=2.0, help="video: seconds between sampled frames")
    ap.add_argument("--change", type=float, default=12.0, help="video: min thumbnail change for a new slide")
    ap.add_argument("--max-slides", type=int, help="video: stop after this many slides")
    ap.add_argument("--out", help="write all results to this JSON file")
    args = ap.parse_args()

    src = Path(args.input)
    print("loading models...", file=sys.stderr, flush=True)
    ocr = OnlineOCR(args.formula_model)
    if src.is_dir():
        items = ((p.name, ocr.image(p)) for p in sorted(src.iterdir()) if p.suffix.lower() in IMAGE_EXT)
    elif src.suffix.lower() in VIDEO_EXT:
        items = ((f"t={r['time_s']}s", r) for r in ocr.video(src, args.every, args.change, args.max_slides))
    else:
        items = [(src.name, ocr.image(src))]

    results = []
    for name, r in items:
        results.append({"source": name, **r})
        print(f"\n===== {name}  ({r['seconds']} s) =====\n{r['text']}", flush=True)
        for f in r["formulas"]:
            print(f"  $ {f}")
    if args.out:
        Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nwrote {len(results)} results to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
