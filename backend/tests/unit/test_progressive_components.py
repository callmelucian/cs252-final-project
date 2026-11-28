"""Progressive indexing building blocks: embedding fusion and versioned index publishing."""
import asyncio
import json

import numpy as np

from app.core.search_index import SearchIndexManager
from app.pipeline.ingestion.embedder import DefaultDenseEmbedder, BaseDenseEmbedder, fuse_unit_vectors


def _unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / np.linalg.norm(v)


def test_fuse_matches_siglip2_balanced_fusion():
    img, txt = _unit([1.0, 0.0, 0.0]), _unit([0.0, 1.0, 0.0])
    fused = fuse_unit_vectors(img, txt)
    assert np.allclose(fused, _unit((img + txt) / 2.0))
    assert np.allclose(fuse_unit_vectors(img, None), img)
    assert np.allclose(fuse_unit_vectors(None, txt), txt)
    assert fuse_unit_vectors(None, None) is None


def test_mock_embedder_fusion_reproduces_its_combined_call():
    emb = DefaultDenseEmbedder(dimension=16)
    combined = asyncio.run(emb.process(text="slide text", image="kf.jpg", dimension=16)).embedding
    img = asyncio.run(emb.process(image="kf.jpg", dimension=16)).embedding
    txt = asyncio.run(emb.process(text="slide text", dimension=16)).embedding
    assert np.allclose(emb.fuse_components(img, txt), combined)


def test_base_embedder_default_fusion_is_balanced():
    assert BaseDenseEmbedder.fuse_components is not DefaultDenseEmbedder.fuse_components
    img, txt = _unit([1, 2, 3]), _unit([3, 2, 1])

    class _E(BaseDenseEmbedder):
        async def process(self, *a, **k):
            raise NotImplementedError

    assert np.allclose(_E().fuse_components(img, txt), _unit((img + txt) / 2))


def _vecs(n, dim=8, seed=0):
    return np.random.RandomState(seed).randn(n, dim).astype(np.float32)


def test_publish_writes_a_new_version_and_metadata_names_it():
    mgr = SearchIndexManager(index_name="idx_versions", embedding_dim=8)
    mgr.reset()
    mgr.add_segments(["s1"], ["alpha"], _vecs(1))
    mgr.reset()
    mgr.add_segments(["s1", "s2"], ["alpha", "beta"], _vecs(2))

    meta = json.loads(mgr.metadata_path.read_text())
    assert meta["version"] == 2 and meta["faiss_file"] == "dense.v2.faiss"
    reloaded = SearchIndexManager(index_name="idx_versions", embedding_dim=8)
    assert reloaded.version == 2 and reloaded.segment_ids == ["s1", "s2"]
    assert reloaded.faiss_index.ntotal == 2


def test_only_current_and_previous_versions_are_kept():
    mgr = SearchIndexManager(index_name="idx_cleanup", embedding_dim=8)
    for n in range(1, 5):
        mgr.reset()
        mgr.add_segments([f"s{i}" for i in range(n)], ["x"] * n, _vecs(n))
    names = sorted(p.name for p in mgr.index_dir.glob("dense*.faiss"))
    assert names == ["dense.v3.faiss", "dense.v4.faiss"]
    assert not list(mgr.index_dir.glob(".*.tmp"))


def test_reader_holding_old_metadata_can_still_open_its_file():
    """A search that read metadata v1 just before v2 was published still finds dense.v1.faiss."""
    mgr = SearchIndexManager(index_name="idx_reader", embedding_dim=8)
    mgr.reset()
    mgr.add_segments(["s1"], ["alpha"], _vecs(1))
    old_meta = json.loads(mgr.metadata_path.read_text())
    mgr.reset()
    mgr.add_segments(["s1", "s2"], ["alpha", "beta"], _vecs(2))
    assert (mgr.index_dir / old_meta["faiss_file"]).exists()


def test_legacy_unversioned_index_still_loads():
    import faiss

    mgr = SearchIndexManager(index_name="idx_legacy", embedding_dim=8)
    index = faiss.IndexFlatIP(8)
    vec = _vecs(1)
    faiss.normalize_L2(vec)
    index.add(vec)
    faiss.write_index(index, str(mgr.index_dir / "dense.faiss"))
    mgr.metadata_path.write_text(json.dumps({"segment_ids": ["old"], "corpus_texts": ["legacy text"], "embedding_dim": 8}))

    loaded = SearchIndexManager(index_name="idx_legacy", embedding_dim=8)
    assert loaded.segment_ids == ["old"] and loaded.faiss_index.ntotal == 1
    loaded.reset()
    loaded.add_segments(["new"], ["fresh"], _vecs(1))
    assert not (loaded.index_dir / "dense.faiss").exists()  # replaced by dense.v1.faiss
