"""
A search loads each video's index once, reuses it until a new version is published,
and never recreates the index folder of a video that has none.

Before the fix the lexical and the dense engine each built a SearchIndexManager per
video per search: two full loads (metadata.json, FAISS file, re-tokenizing, BM25 fit)
for every target video on every query, plus an mkdir for unknown or deleted videos.
"""
import asyncio

import faiss

from app.core.database import INDICES_DIR, SessionLocal
from app.pipeline.orchestrator import default_orchestrator
from app.schemas.search import SearchRequest, SearchTarget


def _search(video_id: str, query: str = "residual skip connections"):
    db = SessionLocal()
    try:
        req = SearchRequest(query=query, target=SearchTarget(type="video", id=video_id),
                            enable_vlm_verification=False)
        return asyncio.run(default_orchestrator.execute_search(db, req))
    finally:
        db.close()


def _upload(client) -> str:
    res = client.post("/api/v1/videos/upload", files={"file": ("cache.mp4", b"fake video", "video/mp4")})
    assert res.status_code == 202, res.text
    return res.json()["video_id"]


def test_index_loaded_once_and_reloaded_after_a_new_version(client, monkeypatch):
    video_id = _upload(client)
    real_read = faiss.read_index
    reads = []

    def counting_read(path, *args):
        reads.append(path)
        return real_read(path, *args)

    monkeypatch.setattr(faiss, "read_index", counting_read)

    first = _search(video_id)
    second = _search(video_id)
    assert first.results_count > 0 and second.results_count == first.results_count
    assert len(reads) == 1, f"expected one index load for two searches, got {len(reads)}"

    assert client.post(f"/api/v1/videos/{video_id}/reindex").status_code == 200  # publishes a new version
    old_file = reads[0]
    reads.clear()  # the reindex reads the old index itself; count the search only
    third = _search(video_id)
    assert len(reads) == 1 and reads[0] != old_file, "a newly published index version must be loaded"
    assert third.results_count == first.results_count


def test_search_does_not_recreate_a_missing_index_folder(client):
    video_id = _upload(client)
    assert client.delete(f"/api/v1/videos/{video_id}").status_code == 204
    from app.pipeline.retrieval.retrievers import DenseVectorSearchEngine, LexicalSearchEngine
    import numpy as np

    assert asyncio.run(LexicalSearchEngine().process(query="anything", video_id=video_id)) == []
    assert asyncio.run(DenseVectorSearchEngine().process(query_vector=np.ones(768, dtype=np.float32),
                                                         video_id=video_id)) == []
    assert not (INDICES_DIR / video_id).exists()
