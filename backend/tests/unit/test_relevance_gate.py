"""
A1: out-of-domain relevance gate.

BM25Plus gives every document a positive floor score, and stopwords such as
"what", "is", "the", "of" used to match everything, so a raw-score gate let
"what is the derivative of a function" through on a linguistics lecture.
These tests pin the shared tokenizer + content-word gate behaviour.
"""
import pytest

from app.core.search_index import SearchIndexManager
from app.core.text_tokenizer import tokenize, content_terms
from app.pipeline.retrieval.ranker import ReciprocalRankFusionRanker
from app.schemas.pipeline import ScoredCandidate, QuerySchema

LINGUISTICS_SEGMENTS = {
    "seg_ling_1": "Introduction to Linguistics. Morphology studies how words are built from morphemes, "
                  "the smallest meaningful units of a language.",
    "seg_ling_2": "Syntax: phrase structure rules and constituency tests. A sentence is made of a noun "
                  "phrase and a verb phrase.",
    "seg_ling_3": "Phonology and phonetics: vowels, consonants, the International Phonetic Alphabet and "
                  "minimal pairs.",
    "seg_ling_4": "Semantics and pragmatics: what is the meaning of a word, and how does context change "
                  "the meaning of an utterance?",
}

OUT_OF_DOMAIN_QUERIES = ["calculus derivatives", "what is the derivative of a function"]
IN_DOMAIN_QUERY = "phrase structure rules in syntax"


def test_tokenizer_strips_stopwords_punctuation_and_plurals():
    assert tokenize("What is the derivative of a function?") == ["derivative", "function"]
    assert tokenize("Calculus, Derivatives!") == ["calculus", "derivative"]
    assert tokenize("VGG-19 layers") == ["vgg", "19", "layer"]
    assert content_terms("Show me the slide about the the of") == set()


def _build_index(name: str) -> SearchIndexManager:
    import numpy as np

    mgr = SearchIndexManager(index_name=name, embedding_dim=8)
    ids = list(LINGUISTICS_SEGMENTS)
    rng = np.random.RandomState(0)
    mgr.add_segments(ids, [LINGUISTICS_SEGMENTS[i] for i in ids], rng.randn(len(ids), 8).astype("float32"))
    return mgr


@pytest.mark.parametrize("query", OUT_OF_DOMAIN_QUERIES)
def test_bm25_returns_no_hits_for_out_of_domain_queries(query):
    mgr = _build_index("a1_bm25_ood")
    assert mgr.search_lexical(query, top_k=5) == []


def test_bm25_finds_in_domain_query():
    mgr = _build_index("a1_bm25_in")
    hits = mgr.search_lexical(IN_DOMAIN_QUERY, top_k=5)
    assert hits and hits[0][0] == "seg_ling_2"


def test_bm25_tokenizer_applies_on_reload():
    _build_index("a1_bm25_reload")
    reloaded = SearchIndexManager(index_name="a1_bm25_reload", embedding_dim=8)
    assert reloaded.search_lexical("what is the derivative of a function") == []
    assert reloaded.search_lexical(IN_DOMAIN_QUERY)[0][0] == "seg_ling_2"


async def _rank(query, lexical, dense):
    ranker = ReciprocalRankFusionRanker(dense_min_cosine=0.60)
    return await ranker.process(
        lexical_scores=lexical,
        dense_scores=dense,
        query_schema=QuerySchema(raw_prompt=query, topic=query),
        min_confidence=0.40,
        max_results=5,
        segment_texts_map=LINGUISTICS_SEGMENTS,
    )


@pytest.mark.anyio
@pytest.mark.parametrize("query", OUT_OF_DOMAIN_QUERIES)
async def test_ranker_gate_rejects_out_of_domain_even_with_high_raw_scores(query):
    # Simulate the old leak: large stopword-driven BM25 scores (4.7-6.6) + weak dense cosines.
    lexical = [ScoredCandidate(segment_id=s, score=6.6 - i) for i, s in enumerate(LINGUISTICS_SEGMENTS)]
    dense = [ScoredCandidate(segment_id=s, score=0.12) for s in LINGUISTICS_SEGMENTS]
    assert await _rank(query, lexical, dense) == []


@pytest.mark.anyio
async def test_ranker_gate_keeps_in_domain_query():
    lexical = [ScoredCandidate(segment_id="seg_ling_2", score=3.1), ScoredCandidate(segment_id="seg_ling_1", score=0.4)]
    dense = [ScoredCandidate(segment_id="seg_ling_2", score=0.2), ScoredCandidate(segment_id="seg_ling_3", score=0.1)]
    candidates = await _rank(IN_DOMAIN_QUERY, lexical, dense)
    assert [c.segment_id for c in candidates] == ["seg_ling_2"]


@pytest.mark.anyio
async def test_ranker_gate_single_shared_term_is_not_enough():
    # "function" alone matching would be one of two content terms -> reject.
    texts = {"seg_x": "The grammatical function of a noun phrase."}
    ranker = ReciprocalRankFusionRanker(dense_min_cosine=0.60)
    out = await ranker.process(
        lexical_scores=[ScoredCandidate(segment_id="seg_x", score=2.0)],
        dense_scores=[],
        query_schema=QuerySchema(raw_prompt="what is the derivative of a function"),
        segment_texts_map=texts,
    )
    assert out == []


@pytest.mark.anyio
async def test_ranker_gate_strong_dense_match_passes_without_terms():
    ranker = ReciprocalRankFusionRanker(dense_min_cosine=0.60)
    out = await ranker.process(
        lexical_scores=[],
        dense_scores=[ScoredCandidate(segment_id="seg_ling_1", score=0.8)],
        query_schema=QuerySchema(raw_prompt="how are words formed"),
        segment_texts_map=LINGUISTICS_SEGMENTS,
    )
    assert [c.segment_id for c in out] == ["seg_ling_1"]
