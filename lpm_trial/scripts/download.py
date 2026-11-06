"""Step 1: download the trial videos with yt-dlp (replaces LPM's youtube-dl)."""
import subprocess
import sys

from common import FFMPEG, lecture_dir, load_videos


def main():
    for v in load_videos():
        out_dir = lecture_dir(v)
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{v['video_id']}.mp4"
        if target.exists():
            print(f"skip {target}")
            continue
        cmd = [
            sys.executable, "-m", "yt_dlp",
            "-f", "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]/b",
            "--merge-output-format", "mp4",
            "--ffmpeg-location", FFMPEG,
            "-o", str(target),
            v["url"],
        ]
        print("download", v["speaker"], v["video_id"], flush=True)
        result = subprocess.run(cmd)
        if result.returncode != 0:
            print(f"FAILED {v['video_id']} (exit {result.returncode})", flush=True)


if __name__ == "__main__":
    main()
