"""
Re-embed already-ingested videos and rebuild their FAISS + BM25 indices from the
segment OCR/ASR text stored in SQLite (no segmentation, ASR or OCR is re-run).

Typical use: indices built before the SigLIP2 switch are 384-d while queries are
now 768-d, so vector search silently returns nothing for those videos.

Usage (from the repo root or backend/):
    python backend/scripts/reindex.py --stale        # only videos whose index dim != embedder dim
    python backend/scripts/reindex.py --all          # every video
    python backend/scripts/reindex.py vid_ab12cd34   # specific video ids

Honours the same .env / USE_REAL_EMBEDDER settings as the server.
"""
import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from app.core.database import Base, SessionLocal, engine, run_schema_migrations  # noqa: E402
from app.core.search_index import SearchIndexManager  # noqa: E402
from app.models.db_models import VideoModel  # noqa: E402
from app.pipeline.orchestrator import PipelineOrchestrator  # noqa: E402


def _select_video_ids(db, args, embed_dim: int):
    if args.video_ids:
        return args.video_ids
    all_ids = [v.id for v in db.query(VideoModel.id).all()]
    if args.all:
        return all_ids
    return [vid for vid in all_ids if SearchIndexManager(index_name=vid, embedding_dim=embed_dim).has_dimension_mismatch]


async def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("video_ids", nargs="*", default=[], help="Video ids to reindex")
    group.add_argument("--all", action="store_true", help="Reindex every video")
    group.add_argument("--stale", action="store_true", help="Reindex videos whose index dimension is outdated")
    args = parser.parse_args(argv)

    Base.metadata.create_all(bind=engine)  # same startup schema setup as main.py
    run_schema_migrations(engine)
    orchestrator = PipelineOrchestrator()
    embed_dim = getattr(orchestrator.embedder, "dimension", 768)
    db = SessionLocal()
    failures = 0
    try:
        video_ids = _select_video_ids(db, args, embed_dim)
        if not video_ids:
            print("Nothing to reindex.")
            return 0
        for vid in video_ids:
            try:
                res = await orchestrator.reindex_video(db=db, video_id=vid)
                print(
                    f"{vid}: {res['segments_indexed']} segment(s), "
                    f"{res['previous_embedding_dim'] or 'empty'}-d -> {res['embedding_dim']}-d"
                )
            except LookupError:
                failures += 1
                print(f"{vid}: video not found", file=sys.stderr)
            except Exception as exc:  # keep going for the other videos
                failures += 1
                print(f"{vid}: FAILED ({type(exc).__name__}: {exc})", file=sys.stderr)
    finally:
        db.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
