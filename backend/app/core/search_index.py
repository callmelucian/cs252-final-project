from collections import OrderedDict
import json
import logging
import os
from pathlib import Path
import threading
from typing import List, Tuple, Optional
import numpy as np
import faiss
from rank_bm25 import BM25Plus
from app.core.database import INDICES_DIR
from app.core.text_tokenizer import tokenize

logger = logging.getLogger("app.core.search_index")

LEGACY_FAISS_FILE = "dense.faiss"

class SearchIndexManager:
    """
    Manages FAISS dense vector search and BM25Plus lexical keyword search.
    Embeddings and tokenized documents are saved per video/corpus under backend/indices/.
    """

    def __init__(self, index_name: str, embedding_dim: int = 768, create: bool = True):
        self.index_name = index_name
        # Dimension the caller (current embedder) expects; embedding_dim is what is stored.
        self.expected_dim = embedding_dim
        self.embedding_dim = embedding_dim
        self.index_dir = INDICES_DIR / index_name
        if create:  # readers pass create=False: a search must not recreate a deleted video's folder
            self.index_dir.mkdir(parents=True, exist_ok=True)
        
        # metadata.json names the FAISS file of the current version (dense.v{n}.faiss).
        # Indices written before versioning use dense.faiss.
        self.faiss_path = self.index_dir / LEGACY_FAISS_FILE
        self.metadata_path = self.index_dir / "metadata.json"
        self.version = 0
        
        self.segment_ids: List[str] = []
        self.corpus_texts: List[str] = []
        self.tokenized_corpus: List[List[str]] = []
        self.bm25: Optional[BM25Plus] = None
        self.faiss_index: faiss.IndexFlatIP = faiss.IndexFlatIP(self.embedding_dim)

        self.load()

    @property
    def stored_dim(self) -> int:
        """Dimension of the vectors actually stored in the FAISS index."""
        return int(self.faiss_index.d)

    @property
    def has_dimension_mismatch(self) -> bool:
        """True when the stored index was built with a different embedder dimension (e.g. 384-d MiniLM)."""
        return self.faiss_index.ntotal > 0 and self.stored_dim != self.expected_dim

    def reset(self):
        """Drop all vectors/texts and start an empty index at the expected dimension (not saved until add)."""
        self.embedding_dim = self.expected_dim
        self.faiss_index = faiss.IndexFlatIP(self.embedding_dim)
        self.segment_ids = []
        self.corpus_texts = []
        self.tokenized_corpus = []
        self.bm25 = None

    def add_segments(self, segment_ids: List[str], texts: List[str], embeddings: np.ndarray):
        """
        Add segments, their text representation (OCR + ASR), and normalized embeddings.
        """
        assert len(segment_ids) == len(texts) == len(embeddings), "Mismatched lengths"
        
        # Ensure float32 and normalized for inner product (cosine similarity)
        vectors = embeddings.astype(np.float32)
        faiss.normalize_L2(vectors)
        self.faiss_index.add(vectors)
        
        self.segment_ids.extend(segment_ids)
        self.corpus_texts.extend(texts)
        self.tokenized_corpus.extend(tokenize(text) for text in texts)
        self._fit_bm25()

        self.save()

    def search_dense(self, query_embedding: np.ndarray, top_k: int = 10) -> List[Tuple[str, float]]:
        """
        Dense vector search using FAISS (Cosine Similarity).
        """
        if self.faiss_index.ntotal == 0:
            return []
            
        vector = query_embedding.astype(np.float32).reshape(1, -1)
        faiss.normalize_L2(vector)
        distances, indices = self.faiss_index.search(vector, min(top_k, self.faiss_index.ntotal))
        
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx != -1 and idx < len(self.segment_ids):
                results.append((self.segment_ids[idx], float(dist)))
        return results

    def search_lexical(self, query: str, top_k: int = 10) -> List[Tuple[str, float]]:
        """
        Lexical keyword search using BM25Plus.
        """
        if not self.bm25 or not self.tokenized_corpus:
            return []
            
        tokenized_query = tokenize(query)
        if not tokenized_query:
            return []

        scores = self.bm25.get_scores(tokenized_query)
        query_terms = set(tokenized_query)
        top_indices = np.argsort(scores)[::-1]

        # BM25Plus gives every document a positive floor score (delta * idf) even
        # when it shares no term with the query, so only keep real term matches.
        results = []
        for idx in top_indices:
            if len(results) >= top_k:
                break
            if query_terms.intersection(self.tokenized_corpus[idx]):
                results.append((self.segment_ids[idx], float(scores[idx])))
        return results

    def _fit_bm25(self):
        """(Re)build BM25Plus over the tokenized corpus; skip if no document has terms."""
        if any(self.tokenized_corpus):
            self.bm25 = BM25Plus(self.tokenized_corpus)
        else:
            self.bm25 = None

    def save(self):
        """
        Persist the FAISS index and metadata as a new version, atomically for readers.

        Progressive ingestion republishes an index while searches read it, so a reader
        must never pair a new dense file with old metadata (or the reverse). The dense
        vectors go to a new file dense.v{n}.faiss first; then metadata.json, which names
        that file, is replaced in one os.replace. Readers open metadata.json first and
        then the file it names. The previous version is kept for readers that already
        read the old metadata; older ones are removed.
        """
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.version += 1
        faiss_file = f"dense.v{self.version}.faiss"
        tmp_faiss = self.index_dir / f".{faiss_file}.tmp"
        faiss.write_index(self.faiss_index, str(tmp_faiss))
        os.replace(tmp_faiss, self.index_dir / faiss_file)

        tmp_meta = self.index_dir / ".metadata.json.tmp"
        with open(tmp_meta, "w", encoding="utf-8") as f:
            json.dump({
                "version": self.version,
                "faiss_file": faiss_file,
                "segment_ids": self.segment_ids,
                "corpus_texts": self.corpus_texts,
                "embedding_dim": self.embedding_dim,
            }, f, indent=2)
        os.replace(tmp_meta, self.metadata_path)
        self.faiss_path = self.index_dir / faiss_file
        self._remove_old_versions(keep={faiss_file, f"dense.v{self.version - 1}.faiss"})

    def _remove_old_versions(self, keep: set):
        for old in list(self.index_dir.glob("dense.v*.faiss")) + [self.index_dir / LEGACY_FAISS_FILE]:
            if old.name not in keep and old.exists():
                try:
                    old.unlink()
                except OSError:
                    pass  # e.g. still open on Windows; removed on a later save

    def load(self):
        """Load FAISS index and metadata from disk if available (metadata first, then the file it names)."""
        if not self.metadata_path.exists():
            return
        try:
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as exc:
            logger.warning(f"[Index Load] Could not read metadata of '{self.index_name}': {exc}")
            return
        faiss_path = self.index_dir / data.get("faiss_file", LEGACY_FAISS_FILE)
        if not faiss_path.exists():
            return
        self.faiss_index = faiss.read_index(str(faiss_path))
        self.faiss_path = faiss_path
        self.version = int(data.get("version", 0))
        self.segment_ids = data.get("segment_ids", [])
        self.corpus_texts = data.get("corpus_texts", [])
        self.embedding_dim = data.get("embedding_dim", self.stored_dim)
        if self.corpus_texts:
            self.tokenized_corpus = [tokenize(t) for t in self.corpus_texts]
            self._fit_bm25()
        if self.has_dimension_mismatch:
            logger.warning(
                f"[Index Dimension Mismatch] Video/index '{self.index_name}' has a {self.stored_dim}-d dense "
                f"index but the current embedder produces {self.expected_dim}-d vectors; vector search is "
                f"disabled for it until re-embedded. Run `python backend/scripts/reindex.py {self.index_name}` "
                f"or POST /api/v1/videos/{self.index_name}/reindex."
            )


# Loaded indices for search, keyed by video id. A search used to load every target
# video's index from disk twice (lexical and dense engine), re-tokenizing every
# segment and refitting BM25 each time.
SEARCH_INDEX_CACHE_SIZE = 32
_search_cache_lock = threading.Lock()
_search_cache: "OrderedDict[str, Tuple[Tuple[int, int, int], SearchIndexManager]]" = OrderedDict()


def get_search_index(index_name: str) -> Optional[SearchIndexManager]:
    """The current published index of a video for searching (read-only), or None if it has none.

    Cached until metadata.json changes. Every publish replaces that file with os.replace
    (a new inode), so a cached entry is never served after a newer version is published.
    """
    metadata_path = INDICES_DIR / index_name / "metadata.json"
    try:
        st = metadata_path.stat()
    except OSError:
        with _search_cache_lock:
            _search_cache.pop(index_name, None)
        return None
    key = (st.st_ino, st.st_mtime_ns, st.st_size)
    with _search_cache_lock:
        hit = _search_cache.get(index_name)
        if hit is not None and hit[0] == key:
            _search_cache.move_to_end(index_name)
            return hit[1]
    mgr = SearchIndexManager(index_name=index_name, create=False)
    with _search_cache_lock:
        _search_cache[index_name] = (key, mgr)
        _search_cache.move_to_end(index_name)
        while len(_search_cache) > SEARCH_INDEX_CACHE_SIZE:
            _search_cache.popitem(last=False)
    return mgr
