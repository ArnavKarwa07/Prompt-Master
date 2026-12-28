"""Unit tests for RAG retrieval, TF-IDF index, embeddings, and file ingestion."""
import io
from unittest.mock import AsyncMock, MagicMock, patch

from docx import Document
import httpx
from pypdf import PdfWriter
import pytest

from app.graph.rag_node import PromptEngineeringKnowledgeBase, RAGNode
from app.services.embeddings import EmbeddingError, EmbeddingService
from app.services.ingestion import FileIngestionService
from app.services.retrieval import TfidfIndex, assemble_within_budget, count_tokens


# ============ Retrieval & KB ============

def test_tfidf_index_ranks_relevant_document_first():
    docs = [
        "Bake sourdough bread with flour, water, yeast, and salt.",
        "Debug Python asyncio deadlocks using task timeouts and logging.",
        "Write compelling marketing copy with emotional storytelling hooks.",
    ]
    index = TfidfIndex(docs, text_fn=lambda d: d)
    results = index.search("Python debugging asyncio timeout", top_k=2)
    assert len(results) >= 1
    assert "asyncio" in results[0][0]
    assert results[0][1] > 0


def test_tfidf_index_ignores_stop_words_only_query():
    index = TfidfIndex(["Python API development"], text_fn=lambda d: d)
    assert index.search("the and is of to a", top_k=3) == []


def test_assemble_within_budget_enforces_limit():
    sections = ["word " * 120, "second " * 120, "third " * 120]
    assembled = assemble_within_budget(sections, max_tokens=200)
    assert assembled
    assert count_tokens(assembled) <= 220
    assert "third" not in assembled


def test_knowledge_base_loads_modern_and_legacy_markdown(tmp_path):
    # Default loads the 9 modernized, source-backed promptmaster reference docs
    kb = PromptEngineeringKnowledgeBase()
    assert len(kb.chunks) == 9

    coding_hits = kb.search("tool calling mcp security", "agent", top_k=3)
    assert len(coding_hits) >= 1

    # Explicit markdown file path still parses cleanly including headerless sections
    custom_md = tmp_path / "custom_kb.md"
    custom_md.write_text(
        "## SECTION: CORE_TECHNIQUES\n### T1: Zero-Shot\nUse direct verbs.\n\n"
        "## SECTION: BEST_PRACTICES_CHECKLIST\n1. Clear role\n2. Clear output format\n",
        encoding="utf-8",
    )
    custom_kb = PromptEngineeringKnowledgeBase(kb_path=custom_md)
    assert len(custom_kb.chunks) == 2
    assert "BEST_PRACTICES_CHECKLIST" in {c.section for c in custom_kb.chunks}


# ============ File Ingestion ============

def test_validate_file_sanitizes_and_rejects_bad_inputs():
    safe = FileIngestionService.validate_file(b"hello world", "../../evil\\notes.txt")
    assert safe == "notes.txt"

    with pytest.raises(ValueError, match="empty"):
        FileIngestionService.validate_file(b"", "empty.txt")

    with pytest.raises(ValueError, match="Unsupported"):
        FileIngestionService.validate_file(b"pngbytes", "image.png")

    with pytest.raises(ValueError, match="Unsupported"):
        FileIngestionService.validate_file(b"docbytes", "legacy.doc")

    with pytest.raises(ValueError, match="exceeds"):
        FileIngestionService.validate_file(b"x" * (6 * 1024 * 1024), "big.txt", max_size_mb=5)


def test_extract_text_formats_and_corrupt_files():
    svc = FileIngestionService(supabase=MagicMock(), embedding_service=MagicMock())

    assert "hello" in svc.extract_text(b"hello world", "a.txt")
    assert "def foo" in svc.extract_text(b"def foo(): return 1\n", "mod.py")

    with pytest.raises(ValueError, match="binary"):
        svc.extract_text(b"abc\x00\x00def", "fake.txt")

    # Real DOCX with paragraph + table
    doc = Document()
    doc.add_paragraph("Project requirements overview")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Metric"
    table.rows[0].cells[1].text = "Latency"
    docx_buf = io.BytesIO()
    doc.save(docx_buf)
    extracted_docx = svc.extract_text(docx_buf.getvalue(), "spec.docx")
    assert "Project requirements overview" in extracted_docx
    assert "Metric | Latency" in extracted_docx

    with pytest.raises(ValueError, match="DOCX"):
        svc.extract_text(b"not a real docx", "broken.docx")

    # Valid empty PDF (no text) returns empty string; corrupt PDF raises ValueError
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    pdf_buf = io.BytesIO()
    writer.write(pdf_buf)
    assert svc.extract_text(pdf_buf.getvalue(), "blank.pdf") == ""

    with pytest.raises(ValueError, match="PDF"):
        svc.extract_text(b"%PDF-corrupted-bytes", "broken.pdf")


def test_chunk_text_overlap_and_tail_preservation():
    svc = FileIngestionService(supabase=MagicMock(), embedding_service=MagicMock())
    text = " ".join(f"token{i}" for i in range(400))
    chunks = svc.chunk_text(text, max_tokens=100, overlap_tokens=20)
    assert len(chunks) >= 4
    # Tail token must never be dropped
    assert "token399" in chunks[-1]

    with pytest.raises(ValueError):
        svc.chunk_text(text, max_tokens=50, overlap_tokens=50)


@pytest.mark.asyncio
async def test_process_file_without_embeddings_uses_tfidf_fallback():
    mock_supabase = AsyncMock()
    mock_supabase.upload_file.return_value = "user-uuid/proj-uuid/notes.md"
    mock_embed = MagicMock()
    mock_embed.is_available = False

    svc = FileIngestionService(supabase=mock_supabase, embedding_service=mock_embed)
    result = await svc.process_file(
        file_content=b"# Architecture\nFastAPI backend with multi-agent routing.",
        filename="notes.md",
        user_id="user_123",
        project_id="proj_123",
    )
    assert result["status"] == "stored_without_embeddings"
    assert result["retrieval_mode"] == "tfidf_fallback"
    assert result["vectors_stored"] == 0
    assert result["chunks_created"] == 1
    mock_supabase.store_user_context_vectors.assert_not_called()


@pytest.mark.asyncio
async def test_process_file_with_embeddings_replaces_old_vectors():
    mock_supabase = AsyncMock()
    mock_supabase.upload_file.return_value = "user-uuid/proj-uuid/guide.txt"
    mock_supabase.store_user_context_vectors.return_value = [{"id": "v1"}]
    mock_embed = AsyncMock()
    mock_embed.is_available = True
    mock_embed.model = "text-embedding-3-small"
    mock_embed.embed_texts.return_value = [[0.1] * 1536]

    svc = FileIngestionService(supabase=mock_supabase, embedding_service=mock_embed)
    result = await svc.process_file(
        file_content=b"Important domain context for prompt optimization.",
        filename="guide.txt",
        user_id="user_123",
        project_id="proj_123",
    )
    assert result["status"] == "indexed"
    assert result["retrieval_mode"] == "vector"
    assert result["vectors_stored"] == 1
    mock_supabase.delete_user_context_vectors_for_file.assert_awaited_once()
    mock_supabase.store_user_context_vectors.assert_awaited_once()


@pytest.mark.asyncio
async def test_process_file_embedding_failure_degrades_gracefully():
    mock_supabase = AsyncMock()
    mock_supabase.upload_file.return_value = "user-uuid/proj-uuid/guide.txt"
    mock_embed = AsyncMock()
    mock_embed.is_available = True
    mock_embed.embed_texts.side_effect = EmbeddingError("rate limit 429")

    svc = FileIngestionService(supabase=mock_supabase, embedding_service=mock_embed)
    result = await svc.process_file(
        file_content=b"Important domain context.",
        filename="guide.txt",
        user_id="user_123",
        project_id="proj_123",
    )
    assert result["status"] == "stored_embedding_failed"
    assert result["retrieval_mode"] == "tfidf_fallback"
    assert result["vectors_stored"] == 0


# ============ Embedding Service ============

@pytest.mark.asyncio
async def test_embedding_service_validates_dimension():
    svc = EmbeddingService(
        api_key="test-key",
        base_url="https://api.example.com/v1",
        model="text-embedding-3-small",
        dimension=4,
    )
    fake_resp = httpx.Response(
        200,
        json={"data": [{"index": 0, "embedding": [0.1, 0.2]}]},  # Wrong dim
    )
    mock_client = AsyncMock()
    mock_client.__aenter__.return_value = mock_client
    mock_client.post.return_value = fake_resp

    with patch("app.services.embeddings.httpx.AsyncClient", return_value=mock_client):
        with pytest.raises(EmbeddingError, match="dimension mismatch"):
            await svc.embed_texts(["hello"])


@pytest.mark.asyncio
async def test_rag_node_vector_and_fallback_modes():
    mock_supabase = AsyncMock()
    mock_supabase.search_user_context.return_value = [
        {
            "file_name": "api_spec.md",
            "content_text": "All endpoints require Bearer JWT authentication.",
            "similarity": 0.91,
        }
    ]
    mock_embed = AsyncMock()
    mock_embed.is_available = True
    mock_embed.embed_query.return_value = [0.2] * 1536

    rag = RAGNode(embedding_service=mock_embed, supabase=mock_supabase)
    text, mode, files = await rag.get_project_context(
        user_id="user_1",
        project_id="proj_1",
        prompt="Write an API client",
        goal="Integrate auth",
    )
    assert mode == "vector"
    assert files == ["api_spec.md"]
    assert "Bearer JWT" in text

    # When vector search fails, gracefully fall back to TF-IDF over project chunks
    mock_embed.embed_query.side_effect = EmbeddingError("timeout")
    mock_supabase.get_project_context_chunks.return_value = [
        {"file_name": "notes.txt", "content_text": "FastAPI auth Bearer JWT setup", "chunk_index": 0}
    ]
    text_fb, mode_fb, files_fb = await rag.get_project_context(
        user_id="user_1",
        project_id="proj_1",
        prompt="JWT auth",
        goal="Setup auth",
    )
    assert mode_fb == "tfidf_fallback"
    assert files_fb == ["notes.txt"]
    assert "FastAPI auth" in text_fb
