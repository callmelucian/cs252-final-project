"""
Standalone check that the Gemini verifier can reach the API.

Usage (from backend/):
    python scripts/check_gemini.py                 # list models + one text call
    python scripts/check_gemini.py --image KF1.jpg KF2.jpg --query "least squares"

Reads GEMINI_API_KEY / GOOGLE_API_KEY from backend/.env. Never prints the key.
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND_DIR / ".env")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", nargs="+", help="Keyframe image(s) to verify against --query, in one request")
    parser.add_argument("--query", default="least squares regression line")
    parser.add_argument("--ocr", default="", help="Optional slide text context")
    parser.add_argument("--list", action="store_true", help="List available Flash models")
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        print("FAIL: GEMINI_API_KEY / GOOGLE_API_KEY is not set in backend/.env")
        return 1
    print(f"Key found ({len(api_key)} chars).")

    try:
        from google import genai
    except ImportError:
        print("FAIL: google-genai is not installed (pip install google-genai)")
        return 1

    from app.pipeline.retrieval.verifier import DEFAULT_GEMINI_MODEL, FastVLMVerifier, VerificationItem

    model_name = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    client = genai.Client(api_key=api_key)

    if args.list:
        names = [m.name for m in client.models.list() if "flash" in (m.name or "")]
        print("Flash models available to this key:")
        for n in sorted(names):
            print("  ", n)

    try:
        resp = client.models.generate_content(model=model_name, contents="Reply with the single word: pong")
        print(f"OK: text call to {model_name} -> {resp.text.strip()!r}")
    except Exception as exc:
        print(f"FAIL: text call to {model_name}: {type(exc).__name__}: {exc}")
        return 1

    if args.image:
        verifier = FastVLMVerifier(model_name=model_name, fallback=None)
        items = [VerificationItem(img, args.ocr, "") for img in args.image]
        recs = asyncio.run(verifier.process_batch(items, args.query))
        print(f"Verifier ({len(items)} image(s), 1 request):")
        for img, rec in zip(args.image, recs):
            print(f"  {Path(img).name}: is_verified={rec.is_verified} confidence={rec.adjusted_confidence} reason={rec.reason!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
