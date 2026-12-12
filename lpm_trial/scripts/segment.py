"""Step 2: slide segmentation + slide images.

Replaces LPM's MTurk slide-segmentation with PySceneDetect (LPM's own
automatic alternative, `detect-content -t 2.0`), then grabs one frame per
slide with ffmpeg like LPM's extract_slide_imgs.py.

Outputs per lecture (LPM layout):
  segments.txt          "Start Time|t1|t2|..." (same encoding as LPM's
                        Answer.startTimeList column; seconds)
  slide_{nnn}.jpg       one frame per slide
  {video_id}.stats.csv  PySceneDetect per-frame metrics (lets us re-threshold)
"""
import argparse
import subprocess

from scenedetect import ContentDetector, SceneManager, StatsManager, open_video

from common import FFMPEG, lecture_dir, load_videos


def detect_starts(video_path, stats_path, threshold, frame_skip):
    video = open_video(str(video_path))
    stats = StatsManager()
    if stats_path.exists():
        stats.load_from_csv(str(stats_path))
    manager = SceneManager(stats)
    manager.add_detector(ContentDetector(threshold=threshold))
    manager.detect_scenes(video, frame_skip=frame_skip, show_progress=False)
    if not stats_path.exists():
        stats.save_to_csv(str(stats_path))
    scenes = manager.get_scene_list(start_in_scene=True)
    # Start of every scene after the first = a slide transition.
    starts = [s.get_seconds() for s, _ in scenes[1:]]
    duration = video.duration.get_seconds()
    return starts, duration


def grab_frame(video_path, t, out_path):
    subprocess.run(
        [FFMPEG, "-y", "-loglevel", "error", "-ss", f"{t:.3f}",
         "-i", str(video_path), "-frames:v", "1", "-q:v", "2", str(out_path)],
        check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, default=2.0)  # LPM's value
    ap.add_argument("--frame-skip", type=int, default=0)
    ap.add_argument("--from-stats", action="store_true",
                    help="reuse saved .stats.csv instead of decoding again")
    args = ap.parse_args()

    for v in load_videos():
        d = lecture_dir(v)
        video_path = d / f"{v['video_id']}.mp4"
        if not video_path.exists():
            print("missing video", video_path)
            continue
        stats_path = d / f"{v['video_id']}.stats.csv"
        if args.from_stats and stats_path.exists():
            # Re-threshold saved metrics (fast, no full detection pass).
            from sweep import MIN_LEN, cuts, load_metrics
            starts = cuts(load_metrics(stats_path), args.threshold)
            duration = v["seconds"]
            print(f"  (re-thresholded saved metrics, min slide {MIN_LEN}s)")
        else:
            starts, duration = detect_starts(
                video_path, stats_path, args.threshold, args.frame_skip)
        (d / "segments.txt").write_text(
            "Start Time|" + "|".join(f"{t:.4f}" for t in starts), encoding="utf-8")

        # Slide n spans [bounds[n], bounds[n+1]]; take a frame 1 s before the
        # end so slide animations have finished building.
        for old in d.glob("slide_*.jpg"):
            old.unlink()
        bounds = [0.0] + starts + [duration]
        for n in range(len(bounds) - 1):
            t = max(bounds[n], bounds[n + 1] - 1.0)
            grab_frame(video_path, t, d / f"slide_{n:03d}.jpg")
        print(f"{v['video_id']}: {len(bounds) - 1} slides "
              f"(LPM manual: {len(v['lpm_starts']) + 1})", flush=True)


if __name__ == "__main__":
    main()
