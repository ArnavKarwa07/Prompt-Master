"""
RAG Node Module
Retrieves prompt engineering best practices and user project context.

Retrieval strategy (honest and transparent):
- Vector similarity search via pgvector (match_knowledge_vectors /
  match_user_context_vectors) when an embedding provider is configured.
- Pure-Python TF-IDF cosine similarity fallback over the local markdown
  knowledge base and extracted project file chunks when embeddings are
  not configured or vector search returns no matches / is unavailable.
"""
import logging
from pathlib import Path
import re
from typing import List, Optional, Tuple

from app.core.config import get_settings
from app.core.supabase_client import SupabaseService, get_optional_supabase_service
from app.services.embeddings import EmbeddingError, EmbeddingService, get_embedding_service
from app.services.retrieval import TfidfIndex, assemble_within_budget

logger = logging.getLogger(__name__)


class KnowledgeChunk:
    """Represents a parsed section/topic chunk from the prompt engineering knowledge base."""

    def __init__(self, section: str, topic: str, content: str):
        self.section = section
        self.topic = topic
        self.content = content.strip()

    @property
    def search_text(self) -> str:
        section_clean = self.section.replace("_", " ")
        return f"{section_clean} {self.topic} {self.content}"

    def to_dict(self) -> dict:
        return {
            "section": self.section,
            "topic": self.topic,
            "content": self.content,
        }


class PromptEngineeringKnowledgeBase:
    """Loads promptmaster knowledge reference docs and indexes chunks with TF-IDF."""

    def __init__(self, kb_path: Optional[Path] = None):
        self.chunks: List[KnowledgeChunk] = []
        self.section_chunks: List[KnowledgeChunk] = []
        self._index: Optional[TfidfIndex[KnowledgeChunk]] = None
        self._load_knowledge_base(kb_path)

    def _load_knowledge_base(self, kb_path: Optional[Path] = None) -> None:
        if kb_path is not None and kb_path.exists():
            try:
                content = kb_path.read_text(encoding="utf-8")
                self._parse_markdown(content)
                self.section_chunks = list(self.chunks)
            except Exception as e:
                logger.warning("Error loading knowledge base (%s); using defaults", type(e).__name__)
        else:
            # Load the modernized, source-backed promptmaster/knowledge/refs/ docs
            try:
                from promptmaster.knowledge.index import list_knowledge_docs

                docs = list_knowledge_docs()
                if docs:
                    # Keep doc-level chunks in self.chunks for backward compatibility
                    self.chunks = [
                        KnowledgeChunk(d.category.upper(), d.title, d.content)
                        for d in docs
                        if d.content.strip()
                    ]
                    # Parse each doc into focused section-level chunks so retrieval fits budget
                    parsed_sections: List[KnowledgeChunk] = []
                    for d in docs:
                        if not d.content.strip():
                            continue
                        doc_sections = self._parse_markdown_to_chunks(
                            d.content,
                            default_section=d.category.upper(),
                            default_topic=d.title,
                            skip_sections=("sources",),
                        )
                        if doc_sections:
                            parsed_sections.extend(doc_sections)
                        else:
                            parsed_sections.append(KnowledgeChunk(d.category.upper(), d.title, d.content))
                    self.section_chunks = parsed_sections
            except Exception as e:
                logger.warning("promptmaster.knowledge unavailable (%s); using defaults", type(e).__name__)

        if not self.chunks:
            self._load_default_knowledge()
            self.section_chunks = list(self.chunks)

        index_source = self.section_chunks or self.chunks
        self._index = TfidfIndex(index_source, text_fn=lambda c: c.search_text)

    def _parse_markdown_to_chunks(
        self,
        content: str,
        default_section: str = "GENERAL",
        default_topic: str = "",
        skip_sections: tuple[str, ...] = (),
    ) -> List[KnowledgeChunk]:
        """Parse markdown content into section/subsection chunks."""
        chunks: List[KnowledgeChunk] = []
        current_section = default_section
        current_topic = default_topic
        current_lines: List[str] = []
        skip_set = {s.lower() for s in skip_sections}

        def flush():
            nonlocal current_lines
            if current_topic.strip().lower() in skip_set or current_section.strip().lower() in skip_set:
                current_lines = []
                return
            body = "\n".join(line for line in current_lines if line.strip() != "---").strip()
            # Drop pure metadata headers (*Category: ...*) when empty after stripping
            if body:
                topic = current_topic or current_section.replace("_", " ").title()
                chunks.append(KnowledgeChunk(current_section, topic, body))
            current_lines = []

        for line in content.splitlines():
            # Skip top-level H1 title line (already captured in default_topic)
            if re.match(r"^#\s+", line):
                continue

            section_match = re.match(r"^##\s+SECTION:\s*(.+)$", line)
            if section_match:
                flush()
                current_section = section_match.group(1).strip()
                current_topic = ""
                continue

            heading_match = re.match(r"^##\s+(.+)$", line)
            if heading_match:
                flush()
                heading = heading_match.group(1).strip()
                current_topic = f"{default_topic} — {heading}" if default_topic else heading
                if heading.strip().lower() in skip_set:
                    current_topic = heading
                continue

            topic_match = re.match(r"^###\s+(?:[^:]+:\s*)?(.+)$", line)
            if topic_match:
                flush()
                current_topic = topic_match.group(1).strip()
                continue

            if line.strip():
                if default_topic and re.match(r"^\*Category:.*\*$", line.strip()):
                    continue
                current_lines.append(line)

        flush()
        return chunks

    def _parse_markdown(self, content: str) -> None:
        """Parse markdown sections and subsections without dropping headerless sections."""
        self.chunks.extend(self._parse_markdown_to_chunks(content))

    def _load_default_knowledge(self) -> None:
        """Built-in fallback prompt engineering reference chunks."""
        defaults = [
            (
                "CORE_TECHNIQUES",
                "Zero-Shot Prompting",
                "Present a clear task without examples for straightforward requests.",
            ),
            (
                "CORE_TECHNIQUES",
                "Few-Shot Prompting",
                "Include 2-5 diverse input-output examples to anchor format and edge-case rules.",
            ),
            (
                "CORE_TECHNIQUES",
                "Chain-of-Thought Prompting",
                "Ask for step-by-step reasoning on logic, debugging, math, and multi-step analysis.",
            ),
            (
                "QUALITY_METRICS",
                "Clarity",
                "Use direct imperative verbs and avoid ambiguous pronouns or vague goals.",
            ),
            (
                "QUALITY_METRICS",
                "Specificity",
                "Specify audience, format, constraints, length, and acceptance criteria explicitly.",
            ),
            (
                "ANTI_PATTERNS",
                "Negative Constraint Trap",
                "State what the model should do positively rather than relying only on 'don't' instructions.",
            ),
            (
                "BEST_PRACTICES_CHECKLIST",
                "Optimization Checklist",
                "1. Clear role 2. Specific task verb 3. Relevant context 4. Constraints 5. Output format 6. Examples 7. Clear delimiters 8. Step-by-step reasoning when complex.",
            ),
        ]
        self.chunks = [KnowledgeChunk(s, t, c) for s, t, c in defaults]

    def search(
        self,
        query: str,
        goal: str = "",
        top_k: int = 5,
        min_score: float = 0.05,
    ) -> List[KnowledgeChunk]:
        """Search knowledge base chunks via TF-IDF cosine similarity."""
        if not self._index:
            return []
        combined = f"{query} {goal}".strip()
        results = self._index.search(combined, top_k=top_k, min_score=min_score)
        return [chunk for chunk, _ in results]


class RAGNode:
    """Retrieves prompt engineering KB context and user project file context."""

    def __init__(
        self,
        knowledge_base: Optional[PromptEngineeringKnowledgeBase] = None,
        embedding_service: Optional[EmbeddingService] = None,
        supabase: Optional[SupabaseService] = None,
    ):
        self.settings = get_settings()
        self.knowledge_base = knowledge_base or PromptEngineeringKnowledgeBase()
        self._embedding_service = embedding_service
        self._supabase = supabase

    @property
    def embedding_service(self) -> EmbeddingService:
        if self._embedding_service is None:
            self._embedding_service = get_embedding_service()
        return self._embedding_service

    @property
    def supabase(self) -> Optional[SupabaseService]:
        if self._supabase is None:
            self._supabase = get_optional_supabase_service()
        return self._supabase

    async def get_relevant_context(
        self,
        prompt: str,
        goal: str,
        agent_type: str = "general",
        use_database: bool = False,
    ) -> str:
        """Fetch prompt engineering KB context (vector first if configured, else TF-IDF)."""
        text, _mode = await self.get_relevant_context_with_mode(
            prompt=prompt,
            goal=goal,
            agent_type=agent_type,
            use_database=use_database,
        )
        return text

    async def get_relevant_context_with_mode(
        self,
        prompt: str,
        goal: str,
        agent_type: str = "general",
        use_database: bool = False,
    ) -> Tuple[str, str]:
        """Return (context_text, retrieval_mode) for the KB."""
        query = f"{agent_type} {goal} {prompt}".strip()
        budget = self.settings.max_kb_context_tokens

        # Try vector search against knowledge_vectors when configured, requested, and non-empty
        if use_database and self.embedding_service.is_available and self.supabase is not None:
            has_vectors = await self.supabase.has_knowledge_vectors()
            if has_vectors:
                try:
                    query_embedding = await self.embedding_service.embed_query(query)
                    matches = await self.supabase.search_vectors(
                        query_embedding=query_embedding,
                        match_threshold=self.settings.rag_match_threshold,
                        match_count=self.settings.rag_match_count,
                    )
                    if matches:
                        sections = []
                        for m in matches:
                            meta = m.get("metadata") or {}
                            topic = meta.get("topic") or meta.get("section") or "Best Practice"
                            body = meta.get("content") or m.get("chunk_summary") or ""
                            if body:
                                sections.append(f"## {topic}\n{body}")
                        assembled = assemble_within_budget(sections, max_tokens=budget)
                        if assembled:
                            return assembled, "vector"
                except (EmbeddingError, Exception) as e:
                    logger.warning("KB vector retrieval failed (%s); using TF-IDF fallback", type(e).__name__)

        # TF-IDF cosine similarity fallback over local markdown KB
        relevant_chunks = self.knowledge_base.search(prompt, goal, top_k=5)
        agent_chunks = self.knowledge_base.search(f"{agent_type} agent optimization", "", top_k=2)

        seen: set[tuple[str, str]] = set()
        merged: list[KnowledgeChunk] = []
        for chunk in relevant_chunks + agent_chunks:
            key = (chunk.section, chunk.topic)
            if key not in seen:
                seen.add(key)
                merged.append(chunk)

        if not merged:
            return self._get_fallback_context(), "default_tips"

        sections = [f"## {c.section} - {c.topic}\n{c.content}" for c in merged]
        assembled = assemble_within_budget(sections, max_tokens=budget)
        return assembled or self._get_fallback_context(), "tfidf_fallback"

    async def get_project_context(
        self,
        user_id: str,
        project_id: str,
        prompt: str,
        goal: str,
    ) -> Tuple[str, str, List[str]]:
        """Retrieve relevant project file context.

        Returns (context_text, retrieval_mode, files_used).
        """
        if not user_id or not project_id or self.supabase is None:
            return "", "none", []

        query = f"{goal}\n{prompt}".strip()
        budget = self.settings.max_project_context_tokens

        # 1. Try pgvector similarity search if embedding provider is configured
        if self.embedding_service.is_available:
            try:
                query_embedding = await self.embedding_service.embed_query(query)
                matches = await self.supabase.search_user_context(
                    user_id=user_id,
                    query_embedding=query_embedding,
                    project_id=project_id,
                    match_threshold=self.settings.rag_match_threshold,
                    match_count=self.settings.rag_match_count,
                )
                if matches:
                    sections: list[str] = []
                    files_used: list[str] = []
                    for m in matches:
                        fname = m.get("file_name") or "project_file"
                        if fname not in files_used:
                            files_used.append(fname)
                        sim = m.get("similarity")
                        sim_label = f", similarity {sim:.2f}" if isinstance(sim, (int, float)) else ""
                        content = m.get("content_text") or ""
                        if content.strip():
                            sections.append(f"=== File: {fname}{sim_label} ===\n{content.strip()}")
                    assembled = assemble_within_budget(sections, max_tokens=budget)
                    if assembled:
                        return assembled, "vector", files_used
            except (EmbeddingError, Exception) as e:
                logger.warning(
                    "Project vector retrieval failed (%s); falling back to TF-IDF",
                    type(e).__name__,
                )

        # 2. Fallback: extract project files and rank chunks with TF-IDF cosine similarity
        try:
            chunks = await self.supabase.get_project_context_chunks(user_id, project_id, query=query)
            if not chunks:
                return "", "none", []

            index = TfidfIndex(chunks, text_fn=lambda c: f"{c['file_name']} {c['content_text']}")
            ranked = index.search(query, top_k=self.settings.rag_match_count, min_score=0.05)
            selected = [c for c, _ in ranked] if ranked else chunks[:2]

            files_used = []
            sections = []
            for c in selected:
                fname = c["file_name"]
                if fname not in files_used:
                    files_used.append(fname)
                sections.append(
                    f"=== File: {fname} (chunk {c['chunk_index'] + 1}) ===\n{c['content_text']}"
                )

            assembled = assemble_within_budget(sections, max_tokens=budget)
            return assembled, "tfidf_fallback" if assembled else "none", files_used
        except Exception as e:
            logger.warning("Project context fallback failed (%s)", type(e).__name__)
            return "", "none", []

    def _get_fallback_context(self) -> str:
        return (
            "PROMPT ENGINEERING BEST PRACTICES:\n\n"
            "- CLARITY: Use direct imperative verbs and avoid ambiguity.\n"
            "- SPECIFICITY: Define constraints, audience, length, and output format.\n"
            "- CONTEXT: Provide domain background and role framing.\n"
            "- EXAMPLES: Add 2-3 few-shot examples when format or tone matters.\n"
            "- STRUCTURE: Use headings, bullets, or XML delimiters for complex tasks.\n"
            "- REASONING: Request step-by-step reasoning for debugging, math, or logic.\n"
        )

    async def get_technique_info(self, technique_name: str) -> str:
        chunks = self.knowledge_base.search(technique_name, "", top_k=3)
        if not chunks:
            return f"No specific information found for technique: {technique_name}"
        return "\n\n".join(c.content for c in chunks)

    async def search_knowledge_base(self, query: str, match_count: int = 5) -> List[dict]:
        chunks = self.knowledge_base.search(query, "", top_k=match_count)
        return [c.to_dict() for c in chunks]


# Singleton management
_rag_node: Optional[RAGNode] = None


def get_rag_node() -> RAGNode:
    """Get or create the RAG node singleton."""
    global _rag_node
    if _rag_node is None:
        _rag_node = RAGNode()
    return _rag_node


def reset_rag_node() -> None:
    """Reset the RAG node singleton (useful for tests)."""
    global _rag_node
    _rag_node = None
