"""Check a segments.json against Data Format Spec v0.1. Returns a list of problems."""
import json
import sys

TOP = {"version", "video_id", "category", "duration", "fps", "resolution",
       "conventions", "pipeline", "segments"}
SEG = {"segment_id", "index", "kind", "start", "end", "keyframe", "keyframe_hash",
       "ocr", "figures", "asr_words", "flags"}
CATEGORIES = {"bio_chem_slide", "cs_slide", "animation", "screencast"}


def validate(doc):
    errs = [f"missing top-level field '{k}'" for k in TOP - doc.keys()]
    if doc.get("category") not in CATEGORIES:
        errs.append(f"bad category {doc.get('category')!r}")
    prev_end = 0.0
    for i, s in enumerate(doc.get("segments", [])):
        where = f"segment {i}"
        errs += [f"{where}: missing '{k}'" for k in SEG - s.keys()]
        if s.get("index") != i:
            errs.append(f"{where}: index {s.get('index')} != position {i}")
        if s.get("segment_id") != f"{doc.get('video_id')}_s{i:04d}":
            errs.append(f"{where}: bad segment_id {s.get('segment_id')!r}")
        if not s.get("start", 0) < s.get("end", 0):
            errs.append(f"{where}: start >= end")
        if abs(s.get("start", 0) - prev_end) > 0.05:
            errs.append(f"{where}: gap/overlap with previous segment")
        prev_end = s.get("end", 0)
        for o in s.get("ocr", []):
            b = o.get("bbox", [])
            if len(b) != 4 or not all(0 <= v <= 1 for v in b) or b[0] > b[2] or b[1] > b[3]:
                errs.append(f"{where}: bad ocr bbox {b}")
        for wd in s.get("asr_words", []):
            if not s["start"] <= wd["start"] < s["end"]:
                errs.append(f"{where}: word {wd['word']!r} at {wd['start']} outside segment")
    if doc.get("segments") and abs(prev_end - doc.get("duration", 0)) > 0.5:
        errs.append("last segment does not end at video duration")
    return errs


if __name__ == "__main__":
    problems = validate(json.load(open(sys.argv[1], encoding="utf-8")))
    print("OK: valid v0.1" if not problems else "\n".join(problems))
    sys.exit(1 if problems else 0)
