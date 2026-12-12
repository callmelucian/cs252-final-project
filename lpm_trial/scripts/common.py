"""Shared paths and helpers for the LPM pipeline trial."""
import csv
import os
from pathlib import Path

TRIAL_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = TRIAL_DIR / "data"
LPM_CSV = Path(os.environ.get(
    "LPM_CSV",
    r"C:\Users\Admin\AppData\Local\Temp\claude\05043f539d5d2099"
    r"\3247854b-137a-41be-8609-0472ca803c04\scratchpad\lpm_src\LPMDataset"
    r"\dataset\raw_video_links.csv"))
FFMPEG = os.environ.get(
    "FFMPEG",
    r"C:\Users\Admin\AppData\Local\Microsoft\WinGet\Packages"
    r"\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
    r"\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe")


def load_videos(limit=5):
    """Return the first `limit` rows of LPM's raw_video_links.csv."""
    with open(LPM_CSV, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))[:limit]
    videos = []
    for r in rows:
        vid = r["video_id"].replace(".mp4", "")
        starts = [float(x) for x in r["Answer.startTimeList"].split("|")[1:]]
        videos.append({
            "speaker": r["speaker"],
            "video_id": vid,
            "url": r["youtube_url"],
            "seconds": float(r["seconds"]),
            "lpm_starts": starts,  # LPM's manual slide start times
        })
    return videos


def lecture_dir(v):
    """LPM layout for single videos: {speaker}/unordered/{video_id}/."""
    return DATA_DIR / v["speaker"] / "unordered" / v["video_id"]
