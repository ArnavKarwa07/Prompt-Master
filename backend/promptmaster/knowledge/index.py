"""
Lightweight Markdown/JSON Knowledge Base Index (No Vector DB Required).

Loads structured reference documents from promptmaster/knowledge/refs/ and the
authoritative source index from promptmaster/knowledge/sources.json. Supports
plain lexical full-text search with stop-word removal.
"""
from collections import Counter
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


def load_sources() -> list[KnowledgeSource]:
    """Load the authoritative source index JSON."""
    if not _SOURCES_FILE.exists():
        return []
    raw = json.loads(_SOURCES_FILE.read_text(encoding="utf-8"))
    return [KnowledgeSource(**entry) for entry in raw]


def list_knowledge_docs(category: Optional[str] = None) -> list[KnowledgeDocument]:
    """Load all structured reference markdown documents."""
    docs: list[KnowledgeDocument] = []
    for meta in _DOC_REGISTRY:
        if category and meta["category"] != category:
            continue
        path = _REFS_DIR / meta["filename"]
        content = path.read_text(encoding="utf-8") if path.exists() else ""
        docs.append(
            KnowledgeDocument(
                id=meta["id"],
                title=meta["title"],
                category=meta["category"],  # type: ignore[arg-type]
                uri=f"promptmaster://knowledge/{meta['id']}",
                summary=meta["summary"],
                content=content,
                last_verified=meta["last_verified"],
            )
        )
    return docs


def get_knowledge_doc(doc_id: str) -> KnowledgeDocument:
    """Fetch a single knowledge reference document by ID."""
    for doc in list_knowledge_docs():
        if doc.id == doc_id:
            return doc
    raise KeyError(f"Unknown knowledge document '{doc_id}'.")


def search_knowledge(query: str, top_k: int = 3) -> list[dict]:
    """Simple full-text TF-IDF search across the structured knowledge markdown files."""
    docs = list_knowledge_docs()
    if not docs or not query.strip():
        return []

    doc_tokens = [_tokenize(f"{d.title} {d.summary} {d.content}") for d in docs]
    df: Counter[str] = Counter()
    for tokens in doc_tokens:
        for term in set(tokens):
            df[term] += 1
    n = len(docs)
    idf = {term: math.log((1 + n) / (1 + c)) + 1.0 for term, c in df.items()}

    q_tokens = _tokenize(query)
    if not q_tokens:
        return []
    q_counts = Counter(q_tokens)
    q_vec = {t: (1.0 + math.log(f)) * idf[t] for t, f in q_counts.items() if t in idf}
    q_norm = math.sqrt(sum(v * v for v in q_vec.values()))
    if q_norm == 0.0:
        return []

    scored: list[tuple[float, KnowledgeDocument]] = []
    for doc, tokens in zip(docs, doc_tokens):
        counts = Counter(tokens)
        d_vec = {t: (1.0 + math.log(f)) * idf[t] for t, f in counts.items() if t in idf}
        d_norm = math.sqrt(sum(v * v for v in d_vec.values()))
        if d_norm == 0.0:
            continue
        dot = sum(v * d_vec.get(t, 0.0) for t, v in q_vec.items())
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
            "score": round(score, 4),
            "last_verified": d.last_verified,
        }
        for score, d in scored[:top_k]
    ]
