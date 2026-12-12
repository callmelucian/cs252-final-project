"""Step 4: per-slide OCR and per-slide spoken text.

OCR: LPM uses Tesseract (free, but its Windows installer needs admin, which
was not available). We use RapidOCR (PaddleOCR models on onnxruntime, pip
only). Output keeps LPM's per-slide file:
  slide_{nnn}_ocr.csv     columns text,left,top,width,height,conf
Spoken: cut the word transcript at the slide boundaries, as LPM does:
  slide_{nnn}_spoken.csv  columns Word,Start,End
"""
import csv

from rapidocr import RapidOCR

from common import lecture_dir, load_videos


def read_bounds(d):
    raw = (d / "segments.txt").read_text(encoding="utf-8").split("|")[1:]
    return [float(x) for x in raw if x]


def ocr_slide(engine, img_path, out_path):
    result = engine(str(img_path))
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["text", "left", "top", "width", "height", "conf"])
        if result.boxes is None:
            return
        for box, text, score in zip(result.boxes, result.txts, result.scores):
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            w.writerow([text, int(min(xs)), int(min(ys)),
                        int(max(xs) - min(xs)), int(max(ys) - min(ys)), f"{score:.3f}"])


def main():
    engine = RapidOCR()
    for v in load_videos():
        d = lecture_dir(v)
        transcript = d / f"{v['video_id']}_transcripts.csv"
        if not (d / "segments.txt").exists():
            continue
        slides = sorted(d.glob("slide_[0-9][0-9][0-9].jpg"))
        for img in slides:
            ocr_slide(engine, img, d / f"{img.stem}_ocr.csv")

        if transcript.exists():
            with open(transcript, encoding="utf-8") as f:
                words = list(csv.DictReader(f))
            bounds = [0.0] + read_bounds(d) + [float("inf")]
            for n in range(len(bounds) - 1):
                lo, hi = bounds[n], bounds[n + 1]
                with open(d / f"slide_{n:03d}_spoken.csv", "w", newline="",
                          encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["Word", "Start", "End"])
                    for wd in words:
                        if lo <= float(wd["Start"]) < hi:
                            w.writerow([wd["Word"], wd["Start"], wd["End"]])
        print(f"{v['video_id']}: OCR on {len(slides)} slides", flush=True)


if __name__ == "__main__":
    main()
