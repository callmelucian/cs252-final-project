"""
A5: indices built with the old 384-d embedder must be detected (warning naming the
video) and repairable by re-embedding the stored segment text, via both
POST /api/v1/videos/{id}/reindex and backend/scripts/reindex.py.
"""
import asyncio
import importlib.util
import logging
from pathlib import Path

import numpy as np

from app.core.database import SessionLocal
from app.core.search_index import SearchIndexManager
from app.models.db_models import VideoModel, SegmentModel, generate_id
from app.pipeline.orchestrator import default_orchestrator
from app.pipeline.retrieval.retrievers import DenseVectorSearchEngine

SLIDES = [
    ("Gradient descent update rule", "we step against the gradient with a learning rate"),
    ("Backpropagation and the chain rule", "gradients flow backwards layer by layer"),
]


def _make_video_with_384d_index() -> str:
    db = SessionLocal()
    try:
        video = VideoModel(id=generate_id("vid"), title="Old 384-d lecture", filename="old.mp4",
                           file_path="/nonexistent/old.mp4", status="ready", slide_count=len(SLIDES))
        db.add(video)
        seg_ids, texts = [], []
        for i, (ocr, asr) in enumerate(SLIDES):
            seg = SegmentModel(id=generate_id("seg"), video_id=video.id, segment_index=i,
                               start_time=i * 60.0, end_time=(i + 1) * 60.0, keyframe_path="",
                               ocr_text=ocr, asr_transcript=asr)
            db.add(seg)
            seg_ids.append(seg.id)
            texts.append(f"{ocr} {asr}")
        db.commit()
        old = SearchIndexManager(index_name=video.id, embedding_dim=384)
        old.add_segments(seg_ids, texts, np.random.RandomState(0).randn(len(SLIDES), 384).astype(np.float32))
        return video.id
    finally:
        db.close()


def _query_vec(dim=768):
    v = np.random.RandomState(1).randn(dim).astype(np.float32)
    return v / np.linalg.norm(v)


def _assert_rebuilt(video_id):
    mgr = SearchIndexManager(index_name=video_id, embedding_dim=768)
    assert mgr.stored_dim == 768 and mgr.faiss_index.ntotal == len(SLIDES)
    assert not mgr.has_dimension_mismatch
    hits = asyncio.run(DenseVectorSearchEngine().process(query_vector=_query_vec(), video_id=video_id))
    assert len(hits) == len(SLIDES)
    assert mgr.search_lexical("gradient descent")


def test_stale_384d_index_logs_warning_and_skips_dense(caplog):
    video_id = _make_video_with_384d_index()
    with caplog.at_level(logging.WARNING, logger="app.core.search_index"):
        mgr = SearchIndexManager(index_name=video_id, embedding_dim=768)
    assert mgr.has_dimension_mismatch and mgr.stored_dim == 384
    assert any(video_id in r.getMessage() and "384-d" in r.getMessage() for r in caplog.records)

    hits = asyncio.run(DenseVectorSearchEngine().process(query_vector=_query_vec(), video_id=video_id))
    assert hits == []
    # Lexical search is unaffected by the dimension mismatch.
    assert mgr.search_lexical("backpropagation")


def test_reindex_endpoint_rebuilds_768d_index(client):
    video_id = _make_video_with_384d_index()
    res = client.post(f"/api/v1/videos/{video_id}/reindex")
    assert res.status_code == 200
    body = res.json()
    assert body == {"video_id": video_id, "segments_indexed": 2, "previous_embedding_dim": 384, "embedding_dim": 768}
    _assert_rebuilt(video_id)


def test_reindex_endpoint_unknown_video(client):
    assert client.post("/api/v1/videos/vid_missing/reindex").status_code == 404


def test_reindex_script_stale_mode(capsys):
    script = Path(__file__).resolve().parents[2] / "scripts" / "reindex.py"
    spec = importlib.util.spec_from_file_location("reindex_script", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    video_id = _make_video_with_384d_index()
    assert asyncio.run(module.main(["--stale"])) == 0
    assert f"{video_id}: 2 segment(s), 384-d -> 768-d" in capsys.readouterr().out
    _assert_rebuilt(video_id)
