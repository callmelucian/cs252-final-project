"""
A1/A2 end-to-end: out-of-domain prompts on a non-math (linguistics) lecture must
return 0 hits through /api/v1/search, with the verifier in both configurations
(USE_REAL_VERIFIER=0 -> DefaultVLMVerifier, =1 without a Gemini key -> FastVLMVerifier
falling back to perceptual), while an in-domain prompt still returns hits.
"""
import asyncio

import numpy as np
import pytest

from app.core.database import SessionLocal
from app.core.search_index import SearchIndexManager
from app.models.db_models import VideoModel, SegmentModel, generate_id
from app.pipeline.orchestrator import default_orchestrator, get_default_verifier_stage

LINGUISTICS_SLIDES = [
    ("Introduction to Linguistics: morphology and morphemes",
     "today we look at how words are built from morphemes the smallest units of meaning"),
    ("Syntax: phrase structure rules and constituency",
     "a sentence is a noun phrase followed by a verb phrase we test constituency with movement"),
    ("Phonology: vowels, consonants and the IPA chart",
     "minimal pairs show which sounds are contrastive in a language"),
    ("Semantics and pragmatics",
     "what is the meaning of a word and how does context change the meaning of an utterance"),
]


def _make_linguistics_video() -> str:
    db = SessionLocal()
    try:
        video = VideoModel(
            id=generate_id("vid"), title="Intro to Linguistics", filename="ling.mp4",
            file_path="/nonexistent/ling.mp4", status="ready", slide_count=len(LINGUISTICS_SLIDES),
        )
        db.add(video)
        seg_ids, texts, embs = [], [], []
        embedder = default_orchestrator.embedder
        for i, (ocr, asr) in enumerate(LINGUISTICS_SLIDES):
            seg = SegmentModel(
                id=generate_id("seg"), video_id=video.id, segment_index=i,
                start_time=i * 60.0, end_time=(i + 1) * 60.0, keyframe_path="",
                ocr_text=ocr, asr_transcript=asr,
            )
            db.add(seg)
            seg_ids.append(seg.id)
            texts.append(f"{ocr} {asr}")
            rec = asyncio.run(embedder.process(text=texts[-1], dimension=embedder.dimension))
            embs.append(rec.embedding)
        db.commit()
        SearchIndexManager(index_name=video.id, embedding_dim=embedder.dimension).add_segments(
            seg_ids, texts, np.array(embs, dtype=np.float32)
        )
        return video.id
    finally:
        db.close()


def _search(client, video_id, query):
    res = client.post("/api/v1/search", json={
        "query": query,
        "target": {"type": "video", "id": video_id},
        "max_results": 5,
        "min_confidence": 0.40,
        "enable_vlm_verification": True,
    })
    assert res.status_code == 200
    return res.json()


@pytest.mark.parametrize("use_real_verifier", ["0", "1"])
def test_out_of_domain_queries_return_no_hits(client, monkeypatch, use_real_verifier):
    monkeypatch.setenv("USE_REAL_VERIFIER", use_real_verifier)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    default_orchestrator.verifier = get_default_verifier_stage()

    video_id = _make_linguistics_video()

    for query in ["calculus derivatives", "what is the derivative of a function"]:
        data = _search(client, video_id, query)
        assert data["results_count"] == 0, (query, data["hits"])

    data = _search(client, video_id, "phrase structure rules in syntax")
    assert data["results_count"] >= 1
    assert data["hits"][0]["slide_snippet"].startswith("Syntax")
