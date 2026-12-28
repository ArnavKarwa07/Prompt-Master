"""
Lightweight Markdown/JSON Knowledge Base Index (No Vector DB Required).

Loads structured reference documents from promptmaster/knowledge/refs/ and the
authoritative source index from promptmaster/knowledge/sources.json. Supports
plain lexical full-text search with stop-word removal.
"""
from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re
from typing import Optional

from promptmaster.models.schemas import KnowledgeDocument, KnowledgeSource

_KNOWLEDGE_DIR = Path(__file__).resolve().parent
_REFS_DIR = _KNOWLEDGE_DIR / "refs"
_SOURCES_FILE = _KNOWLEDGE_DIR / "sources.json"

_STOP_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how", "in",
    "into", "is", "it", "of", "on", "or", "that", "the", "this", "to", "use", "with",
})

_DOC_REGISTRY: list[dict[str, str]] = [
    {
        "id": "foundational-principles",
        "filename": "foundational-principles.md",
        "title": "Foundational Prompt Engineering Principles",
        "category": "foundational",
        "summary": "Core context-independent principles: clarity, explicit objectives, grounding, decomposition, and iterative refinement.",
        "last_verified": "2026-12-27",
    },
    {
        "id": "engineering-techniques",
        "filename": "engineering-techniques.md",
        "title": "Prompt Engineering Techniques & Trade-offs",
        "category": "techniques",
        "summary": "Context-dependent guide to zero-shot, few-shot, structured outputs, decomposition, and verifiable reasoning (avoiding outdated absolutes).",
        "last_verified": "2026-12-27",
    },
    {
        "id": "context-engineering",
        "filename": "context-engineering.md",
        "title": "Context Engineering Architecture",
        "category": "context_engineering",
        "summary": "Curating minimal high-signal context packs, state management, attention budgets, and instruction/data boundaries.",
        "last_verified": "2026-12-27",
    },
    {
        "id": "tool-calling-and-agents",
        "filename": "tool-calling-and-agents.md",
        "title": "Tool Calling, MCP & Agent Instructions",
        "category": "tool_calling",
        "summary": "Designing unambiguous tool descriptions, schemas, error handling, confirmation gates, and agent workflows.",
        "last_verified": "2026-12-27",
    },
    {
        "id": "evaluation-methodology",
        "filename": "evaluation-methodology.md",
        "title": "LLM Evaluation, Rubrics & Experimentation",
        "category": "evaluation",
        "summary": "Separating deterministic checks from model judgments, golden datasets, regression tracking, and latency/token measurement.",
        "last_verified": "2026-12-27",
    },
    {
        "id": "security-and-reliability",
        "filename": "security-and-reliability.md",
        "title": "Prompt Security & Reliability",
        "category": "security",
        "summary": "Defending against prompt injection, untrusted data exfiltration, secret leakage, and malformed model outputs.",
        "last_verified": "2026-12-27",
    },
    {
        "id": "rag-and-long-context",
        "filename": "rag-and-long-context.md",
        "title": "RAG Design & Long-Context Management",
        "category": "context_engineering",
        "summary": "When to use simple lexical search vs embeddings, grounding rules, citation verification, and abstention.",
        "last_verified": "2026-12-27",
    },
    {
        "id": "multimodal-prompting",
        "filename": "multimodal-prompting.md",
        "title": "Multimodal Prompting",
        "category": "techniques",
        "summary": "Grounding instructions for images, PDFs, diagrams, audio, and video with explicit uncertainty handling.",
        "last_verified": "2026-12-27",
    },
    {
        "id": "provider-and-model-guidance",
        "filename": "provider-and-model-guidance.md",
        "title": "Provider & Model-Specific Guidance",
        "category": "provider_specific",
        "summary": "Documented, dated notes separating OpenAI, Anthropic, Google, MCP, and Agent Skills specifics from stable principles.",
        "last_verified": "2026-12-27",
    },
]


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9][a-z0-9_-]*", text.lower()) if len(t) > 1 and t not in _STOP_WORDS]


@lru_cache(maxsize=4)
def _load_sources_cached(sources_path_str: str) -> tuple[KnowledgeSource, ...]:
    path = Path(sources_path_str)
    if not path.exists():
        return ()
    raw = json.loads(path.read_text(encoding="utf-8"))
    return tuple(KnowledgeSource(**entry) for entry in raw)


def load_sources() -> list[KnowledgeSource]:
    """Load the authoritative source index JSON."""
    return list(_load_sources_cached(str(_SOURCES_FILE)))


def _derive_last_verified(doc_id: str, sources: tuple[KnowledgeSource, ...], fallback: str) -> str:
    dates = [
        s.last_verified
        for s in sources
        if doc_id in s.sections and s.last_verified
    ]
    return max(dates) if dates else fallback


@lru_cache(maxsize=4)
def _load_docs_and_index_cached(
    refs_dir_str: str,
    sources_path_str: str,
) -> tuple[tuple[KnowledgeDocument, ...], dict[str, float], tuple[Counter[str], ...], tuple[float, ...]]:
    refs_dir = Path(refs_dir_str)
    sources = _load_sources_cached(sources_path_str)
    docs: list[KnowledgeDocument] = []
    for meta in _DOC_REGISTRY:
        path = refs_dir / meta["filename"]
        content = path.read_text(encoding="utf-8") if path.exists() else ""
        last_verified = _derive_last_verified(meta["id"], sources, meta["last_verified"])
        docs.append(
            KnowledgeDocument(
                id=meta["id"],
                title=meta["title"],
                category=meta["category"],  # type: ignore[arg-type]
                uri=f"promptmaster://knowledge/{meta['id']}",
                summary=meta["summary"],
                content=content,
                last_verified=last_verified,
            )
        )

    doc_counts: list[Counter[str]] = []
    df: Counter[str] = Counter()
    for d in docs:
        tokens = _tokenize(f"{d.title} {d.summary} {d.content}")
        counts = Counter(tokens)
        doc_counts.append(counts)
        for term in counts:
            df[term] += 1

    n = len(docs)
    idf = {term: math.log((1 + n) / (1 + c)) + 1.0 for term, c in df.items()}
    doc_norms: list[float] = []
    for counts in doc_counts:
        norm = math.sqrt(sum(((1.0 + math.log(f)) * idf[t]) ** 2 for t, f in counts.items()))
        doc_norms.append(norm)

    return tuple(docs), idf, tuple(doc_counts), tuple(doc_norms)


def _extract_snippet(doc: KnowledgeDocument, query_terms: set[str], max_lines: int = 2) -> str:
    """Return 1-2 matching content lines as a concise search snippet."""
    matches: list[str] = []
    for raw_line in doc.content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        line_terms = set(_tokenize(line))
        if line_terms & query_terms:
            matches.append(line[:220])
            if len(matches) >= max_lines:
                break
    return " ".join(matches) if matches else doc.summary


def list_knowledge_docs(category: Optional[str] = None) -> list[KnowledgeDocument]:
    """Load all structured reference markdown documents."""
    docs, _, _, _ = _load_docs_and_index_cached(str(_REFS_DIR), str(_SOURCES_FILE))
    if not category:
        return list(docs)
    return [d for d in docs if d.category == category]


def get_knowledge_doc(doc_id: str) -> KnowledgeDocument:
    """Fetch a single knowledge reference document by ID."""
    for doc in list_knowledge_docs():
        if doc.id == doc_id:
            return doc
    raise KeyError(f"Unknown knowledge document '{doc_id}'.")


def search_knowledge(query: str, top_k: int = 3) -> list[dict]:
    """Simple full-text TF-IDF search across the structured knowledge markdown files."""
    if top_k <= 0 or not query or not query.strip():
        return []

    docs, idf, doc_counts, doc_norms = _load_docs_and_index_cached(str(_REFS_DIR), str(_SOURCES_FILE))
    if not docs:
        return []

    q_tokens = _tokenize(query)
    if not q_tokens:
        return []
    q_counts = Counter(q_tokens)
    q_vec = {t: (1.0 + math.log(f)) * idf[t] for t, f in q_counts.items() if t in idf}
    q_norm = math.sqrt(sum(v * v for v in q_vec.values()))
    if q_norm == 0.0:
        return []

    q_term_set = set(q_vec.keys())
    scored: list[tuple[float, KnowledgeDocument]] = []
    for doc, counts, d_norm in zip(docs, doc_counts, doc_norms):
        if d_norm == 0.0:
            continue
        dot = sum(v * ((1.0 + math.log(counts[t])) * idf[t]) for t, v in q_vec.items() if t in counts)
        if dot > 0:
            scored.append((dot / (q_norm * d_norm), doc))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [
        {
            "id": d.id,
            "title": d.title,
            "category": d.category,
            "uri": d.uri,
            "summary": d.summary,
            "snippet": _extract_snippet(d, q_term_set),
            "score": round(score, 4),
            "last_verified": d.last_verified,
        }
        for score, d in scored[:top_k]
    ]
