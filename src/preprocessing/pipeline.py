"""Slide-video preprocessing: video -> segments.json (Data Format Spec v0.1).

Steps: slide segmentation (PySceneDetect) -> keyframe + dHash -> ASR with word
timestamps (faster-whisper) -> OCR on keyframes (RapidOCR) -> export.
Spec: docs/data-format-spec.md
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

DEFAULT_FFMPEG = (r"C:\Users\Admin\AppData\Local\Microsoft\WinGet\Packages"
                  r"\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
                  r"\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe")


def find_ffmpeg():
    return os.environ.get("FFMPEG") or shutil.which("ffmpeg") or DEFAULT_FFMPEG


# ---------------------------------------------------------------- segmentation
def detect_slides(video_path, threshold=8.0, min_len=2.0, sample_fps=2.0):
    """Return (slide start times after 0, duration, fps, (w, h)).

    Compares sampled frames with PySceneDetect's content metric; a cut needs
    metric >= threshold and at least `min_len` seconds since the last cut.
    """
    from scenedetect import ContentDetector, SceneManager, open_video

    video = open_video(str(video_path))
    fps = video.frame_rate
    skip = max(0, int(round(fps / sample_fps)) - 1)
    manager = SceneManager()
    manager.add_detector(ContentDetector(threshold=threshold,
                                         min_scene_len=max(1, int(min_len * fps / (skip + 1)))))
    manager.detect_scenes(video, frame_skip=skip, show_progress=False)
    starts = [float(s.seconds) for s, _ in manager.get_scene_list(start_in_scene=True)[1:]]
    w, h = video.frame_size
    return starts, float(video.duration.seconds), float(fps), (int(w), int(h))


# ------------------------------------------------------------------- keyframes
def grab_frame(ffmpeg, video_path, t, out_path):
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video_path),
                    "-frames:v", "1", "-q:v", "2", str(out_path)], check=True)


def dhash64(img_path):
    """64-bit difference hash as 16 hex chars."""
    img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
    small = cv2.resize(img, (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


# ------------------------------------------------------------------------- ASR
def _add_cuda_dlls():
    site = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    for sub in ("cublas", "cudnn"):
        d = site / sub / "bin"
        if d.exists():
            os.add_dll_directory(str(d))
            os.environ["PATH"] = str(d) + os.pathsep + os.environ["PATH"]


def transcribe(ffmpeg, video_path, model_name="large-v3-turbo", device="auto"):
    """Return [{word, start, end, confidence}] for the whole video."""
    _add_cuda_dlls()
    from faster_whisper import WhisperModel

    raw = subprocess.run([ffmpeg, "-loglevel", "error", "-i", str(video_path), "-vn", "-f", "f32le",
                          "-ac", "1", "-ar", "16000", "-"], check=True, capture_output=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)
    try:
        model = WhisperModel(model_name, device="cuda" if device in ("auto", "cuda") else "cpu",
                             compute_type="float16" if device in ("auto", "cuda") else "int8")
    except Exception:
        if device == "cuda":
            raise
        model = WhisperModel("small.en", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio, language="en", word_timestamps=True, vad_filter=True)
    return [{"word": w.word.strip(), "start": round(w.start, 2), "end": round(w.end, 2),
             "confidence": round(w.probability, 3)}
            for seg in segments for w in seg.words]


# ------------------------------------------------------------------------- OCR
class Ocr:
    def __init__(self):
        from rapidocr import RapidOCR
        self.engine = RapidOCR()

    def read(self, img_path):
        """Return [{text, bbox (normalized x1,y1,x2,y2), confidence, kind}]."""
        h, w = cv2.imread(str(img_path)).shape[:2]
        r = self.engine(str(img_path))
        if r.boxes is None:
            return []
        out = []
        for box, text, score in zip(r.boxes, r.txts, r.scores):
            xs, ys = [float(p[0]) for p in box], [float(p[1]) for p in box]
            out.append({"text": text,
                        "bbox": [round(min(xs) / w, 4), round(min(ys) / h, 4),
                                 round(max(xs) / w, 4), round(max(ys) / h, 4)],
                        "confidence": round(float(score), 3), "kind": "text"})
        return out


# ---------------------------------------------------------------------- export
def run(video_path, out_dir, video_id, category="cs_slide", threshold=8.0, asr_device="auto",
        log=print):
    video_path, out_dir = Path(video_path), Path(out_dir)
    (out_dir / "keyframes").mkdir(parents=True, exist_ok=True)
    ffmpeg = find_ffmpeg()
    timings = {}

    t0 = time.time()
    starts, duration, fps, (w, h) = detect_slides(video_path, threshold=threshold)
    bounds = [0.0] + starts + [duration]
    timings["segment"] = time.time() - t0
    log(f"[segment]  {len(bounds) - 1} slides in {timings['segment']:.1f}s")

    t0 = time.time()
    segments = []
    for n in range(len(bounds) - 1):
        img = out_dir / "keyframes" / f"s{n:04d}.jpg"
        grab_frame(ffmpeg, video_path, max(bounds[n], bounds[n + 1] - 1.0), img)
        segments.append({
            "segment_id": f"{video_id}_s{n:04d}", "index": n, "kind": "slide",
            "start": round(bounds[n], 2), "end": round(bounds[n + 1], 2),
            "keyframe": f"keyframes/s{n:04d}.jpg", "keyframe_hash": dhash64(img),
            "ocr": [], "figures": [], "asr_words": [], "flags": [],
        })
    timings["keyframes"] = time.time() - t0
    log(f"[keyframe] {len(segments)} keyframes in {timings['keyframes']:.1f}s")

    t0 = time.time()
    words = transcribe(ffmpeg, video_path, device=asr_device)
    for wd in words:  # a word belongs to the segment containing its start
        for s in segments:
            if s["start"] <= wd["start"] < s["end"]:
                s["asr_words"].append(wd)
                break
    timings["asr"] = time.time() - t0
    log(f"[asr]      {len(words)} words in {timings['asr']:.1f}s")

    t0 = time.time()
    ocr = Ocr()
    for s in segments:
        s["ocr"] = ocr.read(out_dir / s["keyframe"])
    timings["ocr"] = time.time() - t0
    log(f"[ocr]      {sum(len(s['ocr']) for s in segments)} lines in {timings['ocr']:.1f}s")

    doc = {
        "version": "0.1", "video_id": video_id, "category": category,
        "duration": round(duration, 2), "fps": round(fps, 3), "resolution": [w, h],
        "conventions": {"time": "seconds", "span": "[start, end)", "bbox": "normalized [x1, y1, x2, y2]"},
        "pipeline": {"segmenter": f"pyscenedetect content t={threshold} min_len=2s sample=2fps",
                     "keyframe": "1 s before segment end", "hash": "dhash64",
                     "asr": "faster-whisper large-v3-turbo", "ocr": "rapidocr PP-OCRv6 small",
                     "figures": "not run"},
        "segments": segments,
    }
    out_file = out_dir / "segments.json"
    out_file.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[export]   {out_file}")
    return doc, timings
