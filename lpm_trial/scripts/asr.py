"""Step 3: ASR with word timestamps.

Replaces LPM's paid Google Cloud Speech (ASR.py) with faster-whisper, which
runs locally for free. Output keeps LPM's format:
  {video_id}_transcripts.csv   columns Word,Start,End (seconds)
"""
import argparse
import csv
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from common import FFMPEG, lecture_dir, load_videos


def add_cuda_dlls():
    """Make pip-installed CUDA libraries (nvidia-cublas/cudnn) visible."""
    site = Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    for sub in ("cublas", "cudnn"):
        bin_dir = site / sub / "bin"
        if bin_dir.exists():
            os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()

    add_cuda_dlls()
    from faster_whisper import WhisperModel
    compute = "float16" if args.device == "cuda" else "int8"
    model = WhisperModel(args.model, device=args.device, compute_type=compute)

    for v in load_videos():
        d = lecture_dir(v)
        video_path = d / f"{v['video_id']}.mp4"
        out_csv = d / f"{v['video_id']}_transcripts.csv"
        if not video_path.exists() or out_csv.exists():
            continue
        flac = d / f"{v['video_id']}.flac"  # LPM extracts FLAC audio too
        if not flac.exists():
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", str(video_path),
                            "-vn", "-ac", "1", "-ar", "16000", str(flac)], check=True)

        # Decode with ffmpeg ourselves (faster-whisper's PyAV decoder breaks
        # with the installed PyAV version).
        raw = subprocess.run(
            [FFMPEG, "-loglevel", "error", "-i", str(flac), "-f", "f32le",
             "-ac", "1", "-ar", "16000", "-"], check=True, capture_output=True).stdout
        audio = np.frombuffer(raw, dtype=np.float32)
        segments, info = model.transcribe(
            audio, language="en", word_timestamps=True, vad_filter=True)
        with open(out_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Word", "Start", "End"])
            n = 0
            for seg in segments:
                for word in seg.words:
                    w.writerow([word.word.strip(), f"{word.start:.2f}", f"{word.end:.2f}"])
                    n += 1
        print(f"{v['video_id']}: {n} words, {info.duration:.0f}s audio", flush=True)


if __name__ == "__main__":
    main()
