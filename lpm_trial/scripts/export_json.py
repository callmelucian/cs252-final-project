"""Convert one lecture folder (LPM layout from this trial) into segments.json v0.1.

Usage: python export_json.py <lecture_dir> <video_id> <category> <out_json>
Spec: docs/data-format-spec.md
"""
import csv
import json
import sys
from pathlib import Path

import cv2


def dhash64(img_path):
    """64-bit difference hash as 16 hex chars."""
    img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
    small = cv2.resize(img, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main():
    lecture, video_id, category, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
    starts = [float(x) for x in (lecture / "segments.txt").read_text(encoding="utf-8").split("|")[1:] if x]
    mp4 = next(lecture.glob("*.mp4"))
    cap = cv2.VideoCapture(str(mp4))
    fps = cap.get(cv2.CAP_PROP_FPS)
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
    width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    bounds = [0.0] + starts + [duration]

    segments = []
    for n in range(len(bounds) - 1):
        img = lecture / f"slide_{n:03d}.jpg"
        h, w = cv2.imread(str(img)).shape[:2]
        ocr = []
        for r in read_csv(lecture / f"slide_{n:03d}_ocr.csv"):
            x, y, bw, bh = (int(r[k]) for k in ("left", "top", "width", "height"))
            ocr.append({"text": r["text"],
                        "bbox": [round(x / w, 4), round(y / h, 4), round((x + bw) / w, 4), round((y + bh) / h, 4)],
                        "confidence": float(r["conf"]), "kind": "text"})
        words = [{"word": r["Word"], "start": float(r["Start"]), "end": float(r["End"]), "confidence": None}
                 for r in read_csv(lecture / f"slide_{n:03d}_spoken.csv")]
        segments.append({
            "segment_id": f"{video_id}_s{n:04d}", "index": n, "kind": "slide",
            "start": round(bounds[n], 2), "end": round(bounds[n + 1], 2),
            "keyframe": f"keyframes/s{n:04d}.jpg", "keyframe_hash": dhash64(img),
            "ocr": ocr, "figures": [], "asr_words": words, "flags": [],
        })

    doc = {
        "version": "0.1",
        "video_id": video_id,
        "category": category,
        "duration": round(duration, 2),
        "fps": round(fps, 3),
        "resolution": [width, height],
        "conventions": {"time": "seconds", "span": "[start, end)", "bbox": "normalized [x1, y1, x2, y2]"},
        "pipeline": {"segmenter": "pyscenedetect content t=8 min_len=2s",
                     "keyframe": "1 s before segment end", "hash": "dhash64",
                     "asr": "faster-whisper large-v3-turbo", "ocr": "rapidocr PP-OCRv6 small (ch)",
                     "figures": "not run"},
        "segments": segments,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{out}: {len(segments)} segments, {sum(len(s['asr_words']) for s in segments)} words")


if __name__ == "__main__":
    main()
