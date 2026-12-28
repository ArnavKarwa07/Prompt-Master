"""
Retrieval Utilities
Provides stop-word-filtered tokenization, TF-IDF cosine similarity ranking,
vector cosine similarity, and token-budget context truncation.
"""
from collections import Counter
import logging
import math
import re
from typing import Callable, Generic, Sequence, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

STOP_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
    "can", "could", "did", "do", "does", "doing", "done", "for", "from", "get",
    "got", "had", "has", "have", "having", "he", "her", "here", "hers", "him",
    "his", "how", "i", "if", "in", "into", "is", "it", "its", "just", "me",
    "might", "more", "most", "my", "need", "no", "not", "of", "on", "only",
    "or", "other", "our", "out", "over", "own", "same", "shall", "she", "should",
    "so", "some", "such", "than", "that", "the", "their", "them", "then", "there",
    "these", "they", "this", "those", "through", "to", "too", "under", "up",
    "use", "using", "very", "want", "was", "we", "were", "what", "when", "where",
    "which", "while", "who", "whom", "why", "will", "with", "would", "you", "your",
})

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_+#-]*")

_TIKTOKEN_ENC = None
_TIKTOKEN_ATTEMPTED = False


def _get_encoding():
    """Lazily load tiktoken cl100k_base encoding with offline fallback."""
    global _TIKTOKEN_ENC, _TIKTOKEN_ATTEMPTED
    if not _TIKTOKEN_ATTEMPTED:
        _TIKTOKEN_ATTEMPTED = True
        try:
            import tiktoken
            _TIKTOKEN_ENC = tiktoken.get_encoding("cl100k_base")
        except Exception as e:
            logger.warning("tiktoken encoding unavailable (%s); using approximate token counting", type(e).__name__)
            _TIKTOKEN_ENC = None
    return _TIKTOKEN_ENC


def count_tokens(text: str) -> int:
    """Count tokens using tiktoken when available, otherwise approximate (~4 chars/token)."""
    if not text:
        return 0
    enc = _get_encoding()
    if enc is not None:
        return len(enc.encode(text))
    return max(1, math.ceil(len(text) / 4))


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenization with stop-word removal."""
    if not text:
        return []
    tokens = _TOKEN_RE.findall(text.lower())
    return [t for t in tokens if len(t) > 1 and t not in STOP_WORDS]


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two numeric vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class TfidfIndex(Generic[T]):
    """Lightweight pure-Python TF-IDF index with cosine similarity search.

    Used as the transparent lexical fallback when no embedding provider
    is configured or vector search is unavailable.
    """

    def __init__(self, items: Sequence[T], text_fn: Callable[[T], str]):
        self.items = list(items)
        self._doc_tfs: list[dict[str, float]] = []
        self._doc_norms: list[float] = []
        self._idf: dict[str, float] = {}

        if not self.items:
            return

        doc_tokens: list[list[str]] = [tokenize(text_fn(item)) for item in self.items]
        df: Counter[str] = Counter()
        for tokens in doc_tokens:
            for term in set(tokens):
                df[term] += 1

        n_docs = len(self.items)
        self._idf = {
            term: math.log((1 + n_docs) / (1 + count)) + 1.0
            for term, count in df.items()
        }

        for tokens in doc_tokens:
            if not tokens:
                self._doc_tfs.append({})
                self._doc_norms.append(0.0)
                continue
            counts = Counter(tokens)
            total = len(tokens)
            weights = {
                term: (1.0 + math.log(freq)) * self._idf[term]
                for term, freq in counts.items()
                if term in self._idf
            }
            norm = math.sqrt(sum(w * w for w in weights.values()))
            self._doc_tfs.append(weights)
            self._doc_norms.append(norm)

    def search(
        self,
        query: str,
        top_k: int = 5,
        min_score: float = 0.05,
    ) -> list[tuple[T, float]]:
        """Rank indexed items by TF-IDF cosine similarity to the query."""
        if not self.items or top_k <= 0:
            return []

        q_tokens = tokenize(query)
        if not q_tokens:
            return []

        q_counts = Counter(q_tokens)
        q_weights = {
            term: (1.0 + math.log(freq)) * self._idf[term]
            for term, freq in q_counts.items()
            if term in self._idf
        }
        q_norm = math.sqrt(sum(w * w for w in q_weights.values()))
        if q_norm == 0.0:
            return []

        scored: list[tuple[T, float]] = []
        for item, d_weights, d_norm in zip(self.items, self._doc_tfs, self._doc_norms):
            if d_norm == 0.0:
                continue
            dot = sum(w * d_weights.get(term, 0.0) for term, w in q_weights.items())
            if dot <= 0.0:
                continue
            sim = dot / (q_norm * d_norm)
            if sim >= min_score:
                scored.append((item, sim))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        return scored[:top_k]


def assemble_within_budget(
    sections: Sequence[str],
    max_tokens: int,
    separator: str = "\n\n",
) -> str:
    """Join text sections while respecting a strict token budget."""
    if not sections or max_tokens <= 0:
        return ""

    kept: list[str] = []
    used_tokens = 0
    sep_tokens = count_tokens(separator)

    for section in sections:
        section = section.strip()
        if not section:
            continue
        tokens = count_tokens(section)
        extra_sep = sep_tokens if kept else 0
        if used_tokens + extra_sep + tokens <= max_tokens:
            kept.append(section)
            used_tokens += extra_sep + tokens
        elif not kept:
            # Ensure a single oversized top chunk is cleanly truncated rather than dropped
            char_limit = max(200, int(max_tokens * 3.5))
            kept.append(section[:char_limit].rstrip() + "...[truncated]")
            break
        else:
            break

    return separator.join(kept)
