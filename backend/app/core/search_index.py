import json
import logging
from pathlib import Path
from typing import List, Tuple, Optional
import numpy as np
import faiss
from rank_bm25 import BM25Plus
from app.core.database import INDICES_DIR
from app.core.text_tokenizer import tokenize

logger = logging.getLogger("app.core.search_index")

class SearchIndexManager:
    """
    Manages FAISS dense vector search and BM25Plus lexical keyword search.
    Embeddings and tokenized documents are saved per video/corpus under backend/indices/.
    """

    def __init__(self, index_name: str, embedding_dim: int = 768):
        self.index_name = index_name
        # Dimension the caller (current embedder) expects; embedding_dim is what is stored.
        self.expected_dim = embedding_dim
        self.embedding_dim = embedding_dim
        self.index_dir = INDICES_DIR / index_name
        self.index_dir.mkdir(parents=True, exist_ok=True)
        
        self.faiss_path = self.index_dir / "dense.faiss"
        self.metadata_path = self.index_dir / "metadata.json"
        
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
        """Persist FAISS index and metadata mappings to disk."""
        faiss.write_index(self.faiss_index, str(self.faiss_path))
        with open(self.metadata_path, "w", encoding="utf-8") as f:
            json.dump({
                "segment_ids": self.segment_ids,
                "corpus_texts": self.corpus_texts,
                "embedding_dim": self.embedding_dim,
            }, f, indent=2)

    def load(self):
        """Load FAISS index and metadata from disk if available."""
        if self.faiss_path.exists() and self.metadata_path.exists():
            self.faiss_index = faiss.read_index(str(self.faiss_path))
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                data = json.load(f)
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
