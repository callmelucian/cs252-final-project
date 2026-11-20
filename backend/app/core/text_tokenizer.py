"""
Shared text tokenizer for lexical indexing, querying and relevance gating.

The same function must be used when the BM25 index is built/loaded and when a
query is tokenized, otherwise index terms and query terms drift apart (e.g.
"derivative," vs "derivative").

Pipeline: lowercase -> split on anything that is not a letter/digit (strips
punctuation, keeps Unicode letters) -> drop English stopwords and generic
search-filler words -> very light plural stemming.
"""
from __future__ import annotations

import re
from typing import List, Set

# Generic English stopwords (compact list, no external dependency).
_ENGLISH_STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but",
    "by", "can", "could", "did", "do", "does", "doing", "down", "during", "each", "few", "for",
    "from", "further", "had", "has", "have", "having", "he", "her", "here", "hers", "herself",
    "him", "himself", "his", "how", "i", "if", "in", "into", "is", "it", "its", "itself", "just",
    "me", "more", "most", "my", "myself", "no", "nor", "not", "now", "of", "off", "on", "once",
    "only", "or", "other", "our", "ours", "ourselves", "out", "over", "own", "same", "she",
    "should", "so", "some", "such", "than", "that", "the", "their", "theirs", "them",
    "themselves", "then", "there", "these", "they", "this", "those", "through", "to", "too",
    "under", "until", "up", "very", "was", "we", "were", "what", "when", "where", "which",
    "while", "who", "whom", "why", "will", "with", "would", "you", "your", "yours", "yourself",
    "yourselves", "also", "may", "might", "must", "shall", "us", "let", "lets", "get", "got",
    "s", "t", "d", "ll", "m", "re", "ve", "don", "doesn", "isn", "aren", "wasn", "weren",
}

# Words that describe the search action rather than lecture content.
_QUERY_FILLER_WORDS = {
    "show", "shows", "showing", "find", "finding", "search", "look", "looking", "see",
    "slide", "slides", "lecture", "lectures", "video", "videos", "moment", "part", "section",
    "explain", "explains", "explained", "explaining", "explanation",
    "talk", "talks", "talked", "talking", "discuss", "discusses", "discussed", "discussing",
    "mention", "mentions", "mentioned", "please", "want", "need", "give", "tell",
    "professor", "teacher", "instructor", "speaker",
}

STOPWORDS: Set[str] = _ENGLISH_STOPWORDS | _QUERY_FILLER_WORDS

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def _light_stem(token: str) -> str:
    """Strip a simple plural 's' so 'derivatives' matches 'derivative'."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def tokenize(text: str) -> List[str]:
    """Tokenize text into normalized content terms (order and duplicates preserved)."""
    if not text:
        return []
    tokens: List[str] = []
    for raw in _TOKEN_RE.findall(text.lower()):
        if raw in STOPWORDS:
            continue
        if len(raw) < 2 and not raw.isdigit():
            continue
        tokens.append(_light_stem(raw))
    return tokens


def content_terms(text: str) -> Set[str]:
    """Unique content terms of a text."""
    return set(tokenize(text))
