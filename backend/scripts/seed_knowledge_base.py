"""
Seed Script: Prompt Engineering Knowledge Base -> Supabase pgvector

Usage (from backend/ directory with venv active):
    python scripts/seed_knowledge_base.py

Requires:
    - SUPABASE_URL and SUPABASE_SERVICE_KEY
    - EMBEDDING_API_KEY (or OPENAI_API_KEY)
    - supabase/schema.sql applied (knowledge_vectors table)
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.supabase_client import get_supabase_service
from app.graph.rag_node import PromptEngineeringKnowledgeBase
from app.services.embeddings import get_embedding_service


async def main() -> None:
    embedding_service = get_embedding_service()
    if not embedding_service.is_available:
        print(
            "Error: Embedding provider not configured. "
            "Set EMBEDDING_API_KEY (or OPENAI_API_KEY) in backend/.env.",
            file=sys.stderr,
        )
        sys.exit(1)

    kb = PromptEngineeringKnowledgeBase()
    if not kb.chunks:
        print("No knowledge base chunks found.", file=sys.stderr)
        sys.exit(1)

    print(f"Loaded {len(kb.chunks)} knowledge base chunks. Generating embeddings...")
    texts = [f"{c.section} - {c.topic}\n{c.content}" for c in kb.chunks]
    embeddings = await embedding_service.embed_texts(texts)

    summaries = [f"{c.section}: {c.topic}"[:255] for c in kb.chunks]
    metadata = [
        {
            "section": c.section,
            "topic": c.topic,
            "content": c.content,
            "embedding_model": embedding_service.model,
        }
        for c in kb.chunks
    ]

    supabase = get_supabase_service()
    print("Clearing existing knowledge_vectors rows...")
    await supabase.clear_knowledge_vectors()

    print(f"Inserting {len(embeddings)} vectors into knowledge_vectors...")
    stored = await supabase.store_vectors(embeddings, summaries, metadata)
    print(f"Done! Stored {len(stored)} knowledge base vectors.")


if __name__ == "__main__":
    asyncio.run(main())
