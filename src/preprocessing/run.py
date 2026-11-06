"""CLI: python -m src.preprocessing.run VIDEO --id VIDEO_ID --out OUT_DIR [--category cs_slide]"""
import argparse

from src.preprocessing.pipeline import run
from src.preprocessing.validate import validate


def main():
    ap = argparse.ArgumentParser(description="Slide video -> segments.json (spec v0.1)")
    ap.add_argument("video")
    ap.add_argument("--id", required=True, help="video_id, e.g. lpm_dEh_Zk9d0sE")
    ap.add_argument("--out", required=True, help="output folder for segments.json + keyframes/")
    ap.add_argument("--category", default="cs_slide",
                    choices=["bio_chem_slide", "cs_slide", "animation", "screencast"])
    ap.add_argument("--threshold", type=float, default=8.0)
    ap.add_argument("--asr-device", default="auto", choices=["auto", "cuda", "cpu"])
    args = ap.parse_args()

    doc, timings = run(args.video, args.out, args.id, args.category, args.threshold, args.asr_device)
    problems = validate(doc)
    print(f"[validate] {'OK' if not problems else f'{len(problems)} problems'}")
    for p in problems[:10]:
        print("   ", p)
    print(f"[total]    {sum(timings.values()):.1f}s")


if __name__ == "__main__":
    main()
