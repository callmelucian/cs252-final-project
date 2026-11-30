"""
Progressive indexing: a video is searchable after each stage, with whatever is indexed
so far, and the final index equals what a one-shot (non-progressive) run builds.

The ASR and OCR stages are gated by threading.Events so the test can search between
stages while the ingestion runs in a background thread.
"""
import asyncio
import hashlib
import json
import threading
import time

import numpy as np
import pytest

from app.core.database import SessionLocal, UPLOADS_DIR
from app.core.search_index import SearchIndexManager
from app.models.db_models import JobModel, SegmentModel, VideoModel, generate_id
from app.pipeline.ingestion.asr import DefaultASREngine
from app.pipeline.ingestion.embedder import BaseDenseEmbedder
from app.pipeline.ingestion.ocr import DefaultOCREngine
from app.pipeline.orchestrator import PipelineOrchestrator, build_segment_index_text, segment_formulas
from app.pipeline.retrieval.verifier import DefaultVLMVerifier
from app.schemas.pipeline import DenseEmbeddingRecord
from app.schemas.search import SearchRequest, SearchTarget

DIM = 64
# What each placeholder keyframe (DefaultVisualSegmenter) "looks like" to the test embedder.
KEYFRAME_CONTENT = {
    "seg_001.jpg": "introduction overview convolutional neural networks",
    "seg_002.jpg": "alexnet architecture relu dropout",
    "seg_003.jpg": "vggnet comparison 3x3 filters",
    "seg_004.jpg": "googlenet inception 1x1 convolutions",
    "seg_005.jpg": "resnet deep residual skip connections",
}


def _bag_of_words(text):
    v = np.zeros(DIM, dtype=np.float32)
    for w in text.lower().split():
        v[int(hashlib.md5(w.strip(".,:&").encode()).hexdigest(), 16) % DIM] += 1.0
    n = np.linalg.norm(v)
    return v / n if n else v


class _SharedSpaceEmbedder(BaseDenseEmbedder):
    """Deterministic text/image embedder in one space, fused like SigLIP2 (balanced average)."""

    @property
    def dimension(self):
        return DIM

    async def process(self, text=None, image=None, dimension=DIM, ocr_text=None, asr_text=None):
        img = None
        if image is not None:
            img = _bag_of_words(KEYFRAME_CONTENT.get(str(image).replace("\\", "/").rsplit("/", 1)[-1], "blank"))
        txt = _bag_of_words(text) if text else None
        if img is not None and txt is not None:
            vec, target = (img + txt) / 2.0, "multimodal"
        elif img is not None:
            vec, target = img, "visual"
        else:
            vec, target = (txt if txt is not None else _bag_of_words("slide")), "text"
        vec = vec / (np.linalg.norm(vec) or 1.0)
        return DenseEmbeddingRecord(embedding=vec.tolist(), dimension=DIM, target=target)


class _GatedASR(DefaultASREngine):
    def __init__(self):
        self.release = threading.Event()

    async def process(self, audio_input, language=None):
        assert self.release.wait(10), "test never released ASR"
        return await super().process(audio_input, language)


class _GatedOCR(DefaultOCREngine):
    """Waits before OCR-ing the slides listed in `gates` until each gate is released."""

    def __init__(self, gate_before):
        self.gates = {i: threading.Event() for i in gate_before}

    async def process(self, keyframe_image, slide_index=1):
        if slide_index in self.gates:
            assert self.gates[slide_index].wait(10), f"test never released OCR slide {slide_index}"
        return await super().process(keyframe_image, slide_index)


def _wait_until(pred, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = pred()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("condition not reached in time")


def _video_state(video_id):
    db = SessionLocal()
    try:
        v = db.query(VideoModel).filter(VideoModel.id == video_id).first()
        job = db.query(JobModel).filter(JobModel.video_id == video_id).first()
        stages = {st.stage: st.status for st in job.stages} if job else {}
        return {
            "status": v.status,
            "version": v.index_version or 0,
            "modalities": json.loads(v.indexed_modalities or "[]"),
            "ocr_slides": v.ocr_slides_indexed or 0,
            "job": job.status if job else None,
            "stages": stages,
        }
    finally:
        db.close()


def _search(orch, video_id, query, verify=False):
    db = SessionLocal()
    try:
        req = SearchRequest(query=query, target=SearchTarget(type="video", id=video_id),
                            max_results=5, min_confidence=0.4, enable_vlm_verification=verify)
        return asyncio.run(orch.execute_search(db=db, req=req))
    finally:
        db.close()


def _segment_index(video_id):
    db = SessionLocal()
    try:
        return {s.id: s.segment_index for s in db.query(SegmentModel).filter(SegmentModel.video_id == video_id)}
    finally:
        db.close()


@pytest.fixture
def progressive_video(monkeypatch):
    monkeypatch.setenv("OCR_PUBLISH_EVERY_SLIDES", "2")
    monkeypatch.setenv("OCR_PUBLISH_EVERY_S", "3600")
    db = SessionLocal()
    try:
        vid, job = generate_id("vid"), generate_id("job")
        path = UPLOADS_DIR / f"{vid}.mp4"
        path.write_bytes(b"fake")
        db.add(VideoModel(id=vid, title="Progressive Lecture", filename=path.name, file_path=str(path),
                          status="processing", duration=900.0))
        db.add(JobModel(id=job, video_id=vid, status="queued", progress_percent=0))
        db.commit()
    finally:
        db.close()
    asr, ocr = _GatedASR(), _GatedOCR(gate_before=[1, 3])
    orch = PipelineOrchestrator(asr=asr, ocr=ocr, embedder=_SharedSpaceEmbedder(), verifier=DefaultVLMVerifier())
    errors = []

    def _run():
        try:
            asyncio.run(orch.run_ingestion_pipeline(video_id=vid, job_id=job))
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    yield orch, vid, asr, ocr
    asr.release.set()
    for g in ocr.gates.values():
        g.set()
    t.join(15)
    assert not errors, errors


@pytest.mark.integration
def test_video_is_searchable_after_each_stage(progressive_video):
    orch, vid, asr, ocr = progressive_video

    # After segmentation + visual indexing: image-only index, ASR and OCR still running.
    st = _wait_until(lambda: (s := _video_state(vid))["version"] >= 1 and s["stages"].get("ocr") == "running" and s)
    assert st["status"] == "processing" and st["modalities"] == ["visual"]
    assert st["stages"]["segmenting"] == "done" and st["stages"]["visual_indexing"] == "done"
    assert st["stages"]["transcribing"] == "running" and st["stages"]["ocr"] == "running"

    res = _search(orch, vid, "resnet residual skip connections")
    assert res.hits, "visual-only index should already answer"
    assert _segment_index(vid)[res.hits[0].segment_id] == 5
    assert all(h.partial_index and h.indexed_modalities == ["visual"] for h in res.hits)
    assert any("still being indexed" in w for w in res.warnings)

    # Text-only (mock) verifier cannot judge text-less slides: they come back unverified.
    verified = _search(orch, vid, "resnet residual skip connections", verify=True)
    assert verified.hits and "Unverified" in verified.hits[0].reason

    # ASR done: speech is searchable ("vanishing gradient" is only said, never on a slide).
    asr.release.set()
    _wait_until(lambda: "asr" in _video_state(vid)["modalities"])
    res = _search(orch, vid, "vanishing gradient")
    assert res.hits and _segment_index(vid)[res.hits[0].segment_id] == 5
    assert res.hits[0].partial_index

    # OCR publishes every 2 slides: slides 1-2 indexed while slide 3 is held back.
    ocr.gates[1].set()
    st = _wait_until(lambda: (s := _video_state(vid))["ocr_slides"] >= 2 and s)
    assert st["ocr_slides"] == 2 and "ocr" in st["modalities"] and st["status"] == "processing"
    res = _search(orch, vid, "GPU acceleration")  # on-screen text of slide 2 only
    assert res.hits and _segment_index(vid)[res.hits[0].segment_id] == 2
    assert any("slide text for 2/5 slides" in w for w in res.warnings)

    # Everything done: full index, no partial flags or warnings.
    ocr.gates[3].set()
    st = _wait_until(lambda: (s := _video_state(vid))["job"] == "completed" and s)
    assert st["status"] == "ready" and st["modalities"] == ["visual", "asr", "ocr"] and st["ocr_slides"] == 5
    res = _search(orch, vid, "GPU acceleration")
    assert res.hits and not any(h.partial_index for h in res.hits) and res.warnings == []


@pytest.mark.integration
def test_final_index_equals_one_shot_index(progressive_video):
    orch, vid, asr, ocr = progressive_video
    asr.release.set()
    for g in ocr.gates.values():
        g.set()
    _wait_until(lambda: _video_state(vid)["job"] == "completed")

    db = SessionLocal()
    try:
        segs = db.query(SegmentModel).filter(SegmentModel.video_id == vid).order_by(SegmentModel.start_time).all()
        expected_texts, expected_vecs = [], []
        for s in segs:
            fig_types = [f["type"] for f in json.loads(s.figures_json or "[]")]
            text = build_segment_index_text(s.ocr_text, s.asr_transcript, fig_types, s.segment_index,
                                            formulas=segment_formulas(s.ocr_json))
            rec = asyncio.run(orch.embedder.process(text=text, image=s.keyframe_path, dimension=DIM,
                                                    ocr_text=s.ocr_text, asr_text=s.asr_transcript))
            expected_texts.append(text)
            expected_vecs.append(rec.embedding)
        seg_ids = [s.id for s in segs]
    finally:
        db.close()

    mgr = SearchIndexManager(index_name=vid, embedding_dim=DIM)
    assert mgr.segment_ids == seg_ids
    assert mgr.corpus_texts == expected_texts
    stored = np.vstack([mgr.faiss_index.reconstruct(i) for i in range(mgr.faiss_index.ntotal)])
    assert np.allclose(stored, np.array(expected_vecs, dtype=np.float32), atol=1e-5)
