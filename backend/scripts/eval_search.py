"""
Search evaluation harness.

Reads a JSON file of labelled queries and runs each one through search, then
reports Hit@1, Hit@5, MRR, the correct "not found" rate and latency.

Query file format: a list of entries, or {"queries": [...]} (other top-level
keys such as "_review_status" are ignored):

    {"query": "least squares slope formula", "video_id": "vid_ab12cd34",
     "gold_start": 312.0, "gold_end": 365.0}

- gold_start / gold_end in seconds. A hit counts when its start timestamp lies
  inside [gold_start, gold_end].
- gold_start = gold_end = null means the query should return nothing
  (out-of-domain); it is scored by the "not found" rate.
- Entries whose video_id or gold span is still "TODO" are skipped and listed as
  unlabelled, so a draft file can be run before it has been reviewed.
- "video_title" may be given instead of video_id (in-process mode looks it up).

Usage (from the repo root or backend/):
    python backend/scripts/eval_search.py backend/scripts/eval_queries.sample.json
    python backend/scripts/eval_search.py queries.json --video-id vid_ab12cd34   # fills video_id TODOs
    python backend/scripts/eval_search.py queries.json --api http://localhost:8000
    python backend/scripts/eval_search.py queries.json --no-vlm --json-out results.json

In-process mode (default) uses the same .env / USE_REAL_* settings as the
server and the local SQLite DB + indices; --api calls a running server instead.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TODO = "TODO"

# search_fn(query, video_id) -> list of hits, each a dict with at least "timestamp" (seconds).
SearchFn = Callable[[str, str], List[Dict[str, Any]]]


@dataclass
class QueryResult:
    query: str
    video_id: Optional[str]
    kind: str  # "positive" | "negative" | "unlabelled" | "error"
    gold_start: Optional[float] = None
    gold_end: Optional[float] = None
    first_hit_rank: Optional[int] = None  # 1-based rank of first hit inside the gold span
    returned: int = 0
    top_timestamps: List[float] = field(default_factory=list)
    latency_s: Optional[float] = None
    note: str = ""


def _is_todo(v: Any) -> bool:
    return isinstance(v, str) and v.strip().upper().startswith(TODO)


def load_queries(path: Path) -> List[Dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = data.get("queries", []) if isinstance(data, dict) else data
    if not isinstance(entries, list):
        raise ValueError("query file must be a list or an object with a 'queries' list")
    return entries


def first_hit_rank(hits: List[Dict[str, Any]], gold_start: float, gold_end: float) -> Optional[int]:
    for rank, hit in enumerate(hits, start=1):
        ts = float(hit.get("timestamp", -1))
        if gold_start <= ts <= gold_end:
            return rank
    return None


def run_eval(entries: List[Dict[str, Any]], search_fn: SearchFn, default_video_id: Optional[str] = None) -> List[QueryResult]:
    results: List[QueryResult] = []
    for e in entries:
        query = str(e.get("query", "")).strip()
        video_id = e.get("video_id")
        if (video_id is None or _is_todo(video_id)) and default_video_id:
            video_id = default_video_id
        gs, ge = e.get("gold_start"), e.get("gold_end")

        if not query or _is_todo(query) or not video_id or _is_todo(video_id) or _is_todo(gs) or _is_todo(ge):
            results.append(QueryResult(query, video_id, "unlabelled", note="query, video_id or gold span is TODO"))
            continue
        if (gs is None) != (ge is None):
            results.append(QueryResult(query, video_id, "unlabelled", note="only one of gold_start/gold_end is null"))
            continue

        kind = "negative" if gs is None else "positive"
        res = QueryResult(query, video_id, kind,
                          gold_start=None if gs is None else float(gs),
                          gold_end=None if ge is None else float(ge))
        t0 = time.perf_counter()
        try:
            hits = search_fn(query, video_id)
        except Exception as exc:  # keep going; report it
            res.kind, res.note = "error", f"{type(exc).__name__}: {exc}"
            res.latency_s = time.perf_counter() - t0
            results.append(res)
            continue
        res.latency_s = time.perf_counter() - t0
        res.returned = len(hits)
        res.top_timestamps = [round(float(h.get("timestamp", -1)), 2) for h in hits[:5]]
        if kind == "positive":
            res.first_hit_rank = first_hit_rank(hits, res.gold_start, res.gold_end)
        results.append(res)
    return results


def summarize(results: List[QueryResult]) -> Dict[str, Any]:
    pos = [r for r in results if r.kind == "positive"]
    neg = [r for r in results if r.kind == "negative"]
    lat = [r.latency_s for r in results if r.latency_s is not None]

    def _rate(n: int, d: int) -> Optional[float]:
        return round(n / d, 4) if d else None

    return {
        "positives": len(pos),
        "negatives": len(neg),
        "unlabelled": sum(r.kind == "unlabelled" for r in results),
        "errors": sum(r.kind == "error" for r in results),
        "hit@1": _rate(sum(1 for r in pos if r.first_hit_rank == 1), len(pos)),
        "hit@5": _rate(sum(1 for r in pos if r.first_hit_rank and r.first_hit_rank <= 5), len(pos)),
        "mrr": round(sum(1.0 / r.first_hit_rank for r in pos if r.first_hit_rank) / len(pos), 4) if pos else None,
        "not_found_correct_rate": _rate(sum(1 for r in neg if r.returned == 0), len(neg)),
        "mean_latency_s": round(statistics.mean(lat), 3) if lat else None,
        "median_latency_s": round(statistics.median(lat), 3) if lat else None,
    }


def _fmt(v: Optional[float]) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def print_report(results: List[QueryResult], summary: Dict[str, Any]) -> None:
    print(f"{'kind':<10} {'rank':>4} {'n':>2} {'lat(s)':>7}  query")
    for r in results:
        rank = "-" if r.first_hit_rank is None else str(r.first_hit_rank)
        lat = "" if r.latency_s is None else f"{r.latency_s:.2f}"
        extra = f"  [{r.note}]" if r.note else ""
        if r.kind == "positive" and r.first_hit_rank is None:
            extra += f"  gold={r.gold_start}-{r.gold_end} got={r.top_timestamps}"
        print(f"{r.kind:<10} {rank:>4} {r.returned:>2} {lat:>7}  {r.query}{extra}")
    print()
    print(f"queries: {summary['positives']} positive, {summary['negatives']} should-be-empty, "
          f"{summary['unlabelled']} unlabelled (skipped), {summary['errors']} errors")
    print(f"Hit@1 {_fmt(summary['hit@1'])}   Hit@5 {_fmt(summary['hit@5'])}   MRR {_fmt(summary['mrr'])}")
    print(f"correct 'not found' rate {_fmt(summary['not_found_correct_rate'])}")
    secs = lambda v: "n/a" if v is None else f"{v:.3f}s"  # noqa: E731
    print(f"latency mean {secs(summary['mean_latency_s'])}   median {secs(summary['median_latency_s'])}")


def make_inprocess_search(max_results: int, min_confidence: Optional[float], vlm: bool,
                          ai_provider: Optional[str] = None) -> SearchFn:
    from app.core.database import SessionLocal
    from app.pipeline.orchestrator import default_orchestrator
    from app.schemas.search import SearchRequest, SearchTarget

    def _search(query: str, video_id: str) -> List[Dict[str, Any]]:
        kwargs: Dict[str, Any] = dict(query=query, target=SearchTarget(type="video", id=video_id),
                                      max_results=max_results, enable_vlm_verification=vlm)
        if min_confidence is not None:
            kwargs["min_confidence"] = min_confidence
        if ai_provider is not None:
            kwargs["ai_provider"] = ai_provider
        db = SessionLocal()
        try:
            resp = asyncio.run(default_orchestrator.execute_search(db=db, req=SearchRequest(**kwargs)))
        finally:
            db.close()
        return [h.model_dump() for h in resp.hits]

    return _search


def make_api_search(base_url: str, max_results: int, min_confidence: Optional[float], vlm: bool,
                    ai_provider: Optional[str] = None) -> SearchFn:
    import httpx

    url = base_url.rstrip("/") + "/api/v1/search"

    def _search(query: str, video_id: str) -> List[Dict[str, Any]]:
        body: Dict[str, Any] = {"query": query, "target": {"type": "video", "id": video_id},
                                "max_results": max_results, "enable_vlm_verification": vlm}
        if min_confidence is not None:
            body["min_confidence"] = min_confidence
        if ai_provider is not None:
            body["ai_provider"] = ai_provider
        r = httpx.post(url, json=body, timeout=120.0)
        r.raise_for_status()
        return r.json().get("hits", [])

    return _search


def resolve_titles(entries: List[Dict[str, Any]]) -> None:
    """Fill video_id from video_title (exact title match in the local DB) where video_id is missing/TODO."""
    from app.core.database import SessionLocal
    from app.models.db_models import VideoModel

    db = SessionLocal()
    try:
        for e in entries:
            title = e.get("video_title")
            if title and (e.get("video_id") is None or _is_todo(e.get("video_id"))):
                v = db.query(VideoModel).filter(VideoModel.title == title).order_by(VideoModel.created_at.desc()).first()
                if v:
                    e["video_id"] = v.id
    finally:
        db.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("queries", type=Path, help="JSON file of {query, video_id, gold_start, gold_end}")
    parser.add_argument("--video-id", help="Use this video for entries whose video_id is null/TODO")
    parser.add_argument("--api", metavar="BASE_URL", help="Query a running server instead of searching in-process")
    parser.add_argument("--max-results", type=int, default=5)
    parser.add_argument("--min-confidence", type=float, default=None, help="Default: the API default")
    parser.add_argument("--no-vlm", action="store_true", help="Disable the Gemini/VLM verifier")
    parser.add_argument("--ai-provider", choices=["gemini", "claude", "hf_local", "none"],
                        help="Verifier to use for each search (default: the server's own)")
    parser.add_argument("--json-out", type=Path, help="Write per-query results + summary here")
    args = parser.parse_args(argv)

    entries = load_queries(args.queries)
    vlm = not args.no_vlm
    if args.api:
        search_fn = make_api_search(args.api, args.max_results, args.min_confidence, vlm, args.ai_provider)
    else:
        from dotenv import load_dotenv

        load_dotenv()
        from app.core.database import Base, engine, run_schema_migrations
        import app.models  # noqa: F401  (register tables)

        Base.metadata.create_all(bind=engine)  # same startup schema setup as main.py
        run_schema_migrations(engine)
        resolve_titles(entries)
        search_fn = make_inprocess_search(args.max_results, args.min_confidence, vlm, args.ai_provider)

    results = run_eval(entries, search_fn, default_video_id=args.video_id)
    summary = summarize(results)
    print_report(results, summary)
    if args.json_out:
        args.json_out.write_text(json.dumps({"summary": summary, "results": [asdict(r) for r in results]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
