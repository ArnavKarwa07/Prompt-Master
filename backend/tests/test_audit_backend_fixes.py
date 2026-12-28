"""Tests verifying all backend, agent, RAG, and security audit fixes."""
import base64
import io
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import uuid
import zipfile

from fastapi import HTTPException
from fastapi.testclient import TestClient
from jwt.exceptions import PyJWKClientError
from pydantic import ValidationError
from pypdf import PdfWriter
import pytest

from app.agents import clear_agent_cache, get_agent
from app.api.routes._helpers import is_missing_user_id_column_error
from app.api.routes.toolkit import CompareRequest, TestRunRequest
from app.core.auth import (
    ClerkUser,
    _CooldownJWKClient,
    clerk_user_id_to_uuid,
    get_current_user,
    get_optional_user,
)
from app.core.config import Settings, get_settings
from app.core.security import sanitize_filename
from app.core.supabase_client import SupabaseService, get_supabase_service
from app.graph.rag_node import PromptEngineeringKnowledgeBase, RAGNode
from app.graph.workflow import build_graph, run_prompt_optimization
from app.main import app
from app.services.ingestion import MAX_DOCX_UNCOMPRESSED_BYTES, MAX_PDF_PAGES, FileIngestionService


@pytest.fixture(autouse=True)
def _clean_agent_cache():
    clear_agent_cache()
    yield
    clear_agent_cache()


# ============ 1. CORS expose_headers & OPTIONS /health middleware ordering ============


def test_cors_exposes_retry_after_and_health_options_allows_unlisted_origin():
    with TestClient(app) as tc:
        # Unlisted origin preflight on /health must succeed with Access-Control-Allow-Origin: *
        r_health = tc.options(
            "/health",
            headers={
                "Origin": "https://monitoring.unlisted-example.org",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert r_health.status_code == 200
        assert r_health.headers.get("access-control-allow-origin") == "*"

        # Regular CORS response for an allowed origin exposes Retry-After
        r_api = tc.get(
            "/api/v1/toolkit/status",
            headers={"Origin": "https://prompt-master-sepia.vercel.app"},
        )
        assert r_api.status_code == 200
        expose = (r_api.headers.get("access-control-expose-headers") or "").lower()
        assert "retry-after" in expose


# ============ 2. Config precedence & default CORS cleanup ============


def test_gemini_env_var_overrides_dotenv_and_default_cors_drops_backend_origin(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("GEMINI_API_KEY=dotenv-key\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "process-env-key")
    s = Settings(_env_file=env_file)
    assert s._resolved_gemini_key == "process-env-key"

    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    s_prod = Settings(_env_file=None, debug=False)
    assert "https://prompt-master-tbkm.onrender.com" not in s_prod.cors_origins_list
    assert "https://prompt-master-sepia.vercel.app" in s_prod.cors_origins_list


# ============ 3. Auth: get_optional_user, JWT header validation, JWKS cooldown ============


@pytest.mark.asyncio
async def test_get_optional_user_distinguishes_missing_vs_invalid_header():
    from starlette.requests import Request

    def _make_req(headers: dict[str, str]) -> Request:
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/prompts/optimize",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        }
        return Request(scope)

    # No Authorization header -> guest mode (None)
    assert await get_optional_user(_make_req({}), credentials=None) is None

    # Present non-Bearer header -> 401
    with pytest.raises(HTTPException) as exc_bad:
        await get_optional_user(_make_req({"Authorization": "Basic abc123"}), credentials=None)
    assert exc_bad.value.status_code == 401

    # Expired/invalid Bearer token -> propagates 401 instead of silently downgrading to guest
    creds = SimpleNamespace(scheme="Bearer", credentials="expired.jwt.token")
    with patch("app.core.auth.verify_clerk_token", AsyncMock(side_effect=HTTPException(status_code=401, detail="Token has expired"))):
        with pytest.raises(HTTPException) as exc_exp:
            await get_optional_user(_make_req({"Authorization": "Bearer expired.jwt.token"}), credentials=creds)
    assert exc_exp.value.status_code == 401


def _make_unsigned_jwt(header: dict) -> str:
    h = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=").decode()
    p = base64.urlsafe_b64encode(b'{"sub":"u1"}').rstrip(b"=").decode()
    return f"{h}.{p}.sig"


def test_jwk_client_validates_jwt_header_and_enforces_refresh_cooldown():
    client = _CooldownJWKClient("https://example.clerk.accounts.dev/.well-known/jwks.json", refresh_cooldown_seconds=30.0)
    mock_inner = MagicMock()
    client._client = mock_inner

    # Malformed token rejected before hitting network
    with pytest.raises(PyJWKClientError, match="Malformed JWT"):
        client.get_signing_key_from_jwt("not-a-jwt")
    mock_inner.get_signing_key_from_jwt.assert_not_called()

    # Missing kid rejected before hitting network
    with pytest.raises(PyJWKClientError, match="kid"):
        client.get_signing_key_from_jwt(_make_unsigned_jwt({"alg": "RS256"}))
    mock_inner.get_signing_key_from_jwt.assert_not_called()

    # First unknown kid triggers fetch; second unknown kid inside cooldown is blocked locally
    mock_inner.get_signing_key_from_jwt.side_effect = PyJWKClientError("Unable to find key")
    with pytest.raises(PyJWKClientError):
        client.get_signing_key_from_jwt(_make_unsigned_jwt({"alg": "RS256", "kid": "kid-1"}))
    assert mock_inner.get_signing_key_from_jwt.call_count == 1

    with pytest.raises(PyJWKClientError, match="cooldown"):
        client.get_signing_key_from_jwt(_make_unsigned_jwt({"alg": "RS256", "kid": "kid-2"}))
    assert mock_inner.get_signing_key_from_jwt.call_count == 1


# ============ 4. Security: non-ASCII filename hash deduplication ============


def test_sanitize_filename_hashes_non_ascii_collisions():
    a = sanitize_filename("文档.pdf")
    b = sanitize_filename("보고서.pdf")
    c = sanitize_filename("file.pdf")
    assert a.startswith("file_") and a.endswith(".pdf")
    assert b.startswith("file_") and b.endswith(".pdf")
    assert a != b
    assert c == "file.pdf"
    assert sanitize_filename("文档.pdf") == a  # deterministic


# ============ 5. Ingestion guards: DOCX zip bomb & PDF page cap ============


def test_docx_zip_bomb_guard_and_pdf_page_cap():
    svc = FileIngestionService(supabase=MagicMock(), embedding_service=MagicMock())

    # Fake DOCX archive whose uncompressed size exceeds 25 MB
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", b"A" * (MAX_DOCX_UNCOMPRESSED_BYTES + 1024))
    with pytest.raises(ValueError, match="uncompressed size"):
        svc.extract_text(buf.getvalue(), "bomb.docx")

    # PDF exceeding MAX_PDF_PAGES
    writer = PdfWriter()
    for _ in range(MAX_PDF_PAGES + 1):
        writer.add_blank_page(width=100, height=100)
    pdf_buf = io.BytesIO()
    writer.write(pdf_buf)
    with pytest.raises(ValueError, match="page count"):
        svc.extract_text(pdf_buf.getvalue(), "too_many_pages.pdf")


# ============ 6. LangGraph supervisor short-circuit & analyze-only 429 propagation ============


@pytest.mark.asyncio
async def test_supervisor_error_short_circuits_graph_without_calling_rag_or_agent():
    graph = build_graph()
    assert set(graph.nodes) >= {"supervisor", "rag", "coding_agent", "creative_agent", "analyst_agent", "general_agent"}

    mock_sup = AsyncMock()
    mock_sup.classify.return_value = {
        "agent": "general",
        "confidence": 0.5,
        "reasoning": "Rate limited by provider",
        "error_code": "rate_limit",
        "status_code": 429,
        "retry_after_seconds": 15.0,
    }
    mock_rag = AsyncMock()

    with (
        patch("app.graph.workflow.get_supervisor", return_value=mock_sup),
        patch("app.graph.workflow.get_rag_node", return_value=mock_rag),
    ):
        result = await run_prompt_optimization(prompt="hello", goal="test")

    assert result["error_code"] == "rate_limit"
    assert result["error_status_code"] == 429
    assert result["error_retry_after"] == pytest.approx(15.0)
    mock_rag.get_relevant_context_with_mode.assert_not_called()
    mock_rag.get_project_context.assert_not_called()


def test_analyze_only_propagates_429_and_retry_after():
    mock_sup = AsyncMock()
    mock_sup.classify.return_value = {
        "agent": "general",
        "confidence": 0.5,
        "reasoning": "Provider rate limited",
        "error_code": "rate_limit",
        "status_code": 429,
        "retry_after_seconds": 11.2,
    }
    with (
        TestClient(app) as tc,
        patch("app.graph.supervisor.get_supervisor", return_value=mock_sup),
    ):
        resp = tc.post("/api/v1/prompts/analyze-only", json={"prompt": "hi", "goal": "test"})
    assert resp.status_code == 429
    assert resp.headers.get("retry-after") == "12"


# ============ 7. Section-level KB chunking ============


def test_knowledge_base_indexes_section_level_chunks_and_preserves_doc_count():
    kb = PromptEngineeringKnowledgeBase()
    assert len(kb.chunks) == 9
    assert len(kb.section_chunks) > len(kb.chunks)
    hits = kb.search("MCP Server Design stdio", "tool annotations", top_k=2)
    assert hits
    # Returned chunk should be a focused section, far smaller than the entire document
    assert len(hits[0].content) < 2000


# ============ 8. RAG skips KB embedding call when knowledge_vectors is empty ============


@pytest.mark.asyncio
async def test_rag_node_skips_embedding_when_kb_table_empty():
    mock_supabase = AsyncMock()
    mock_supabase.has_knowledge_vectors.return_value = False
    mock_embed = AsyncMock()
    mock_embed.is_available = True

    rag = RAGNode(embedding_service=mock_embed, supabase=mock_supabase)
    text, mode = await rag.get_relevant_context_with_mode(
        prompt="debug async python",
        goal="fix deadlock",
        agent_type="coding",
        use_database=True,
    )
    assert mode == "tfidf_fallback"
    assert text
    mock_embed.embed_query.assert_not_called()
    mock_supabase.search_vectors.assert_not_called()


# ============ 9. Supabase fixes: empty cap count, pagination, 404 delete ============


@pytest.mark.asyncio
async def test_enforce_global_prompt_cap_returns_zero_when_delete_returns_empty():
    mock_client = MagicMock()
    rows = [{"id": f"r{i}", "created_at": f"2026-01-{i+1:02d}"} for i in range(5)]
    (
        mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.execute
    ).return_value = SimpleNamespace(data=rows)
    (
        mock_client.table.return_value.delete.return_value.in_.return_value.execute
    ).return_value = SimpleNamespace(data=[])

    svc = SupabaseService(client=mock_client)
    deleted = await svc.enforce_global_prompt_cap("user_1", cap=2)
    assert deleted == 0


@pytest.mark.asyncio
async def test_delete_project_paginates_storage_listing():
    mock_client = MagicMock()
    page_1 = [{"name": f"f{i}.txt", "id": f"id-{i}", "metadata": {"size": 10}} for i in range(100)]
    page_2 = [{"name": f"f{i}.txt", "id": f"id-{i}", "metadata": {"size": 10}} for i in range(100, 125)]
    mock_storage = mock_client.storage.from_.return_value
    mock_storage.list.side_effect = [page_1, page_2]
    mock_storage.remove.return_value = [{"name": "ok"}]

    svc = SupabaseService(client=mock_client)
    await svc.delete_project("proj-1", user_id="user_1")

    assert mock_storage.list.call_count == 2
    removed_paths = mock_storage.remove.call_args[0][0]
    assert len(removed_paths) == 125


def test_delete_project_file_returns_404_when_missing():
    user = ClerkUser(id="user_del", email="del@example.com")
    pid = str(uuid.uuid4())
    sb = AsyncMock()
    sb.get_project.return_value = {"id": pid, "name": "P", "user_id": clerk_user_id_to_uuid(user.id)}
    sb.delete_project_file.return_value = False

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_supabase_service] = lambda: sb
    try:
        with TestClient(app) as tc:
            resp = tc.delete(f"/api/v1/projects/{pid}/files/missing.txt")
        assert resp.status_code == 404
    finally:
        app.dependency_overrides.clear()


# ============ 10. Toolkit validation caps & PostgREST error helper ============


def test_toolkit_caps_and_postgrest_error_matching():
    with pytest.raises(ValidationError, match="Too many executions"):
        CompareRequest(
            candidates=[{"label": f"c{i}", "prompt": "p"} for i in range(6)],
            objective="Compare",
            test_cases=[{"id": f"t{i}", "input_variables": {"x": "1"}} for i in range(6)],
        )

    with pytest.raises(ValidationError):
        TestRunRequest(
            prompt="hello",
            test_cases=[{"id": "t1", "input_variables": {}}],
            prompt_label="x" * 121,
        )

    with pytest.raises(ValidationError):
        TestRunRequest(
            prompt="hello",
            test_cases=[{"id": "t1", "input_variables": {}}],
            system_prompt="x" * 20001,
        )

    class _PgErr(Exception):
        def __init__(self, code: str, msg: str):
            super().__init__(msg)
            self.code = code

    assert is_missing_user_id_column_error(_PgErr("42703", "column prompt_history.user_id does not exist"))
    assert is_missing_user_id_column_error(_PgErr("PGRST204", "Could not find the 'user_id' column"))
    assert not is_missing_user_id_column_error(_PgErr("23505", "duplicate key value"))


# ============ 11. BaseAgent singleton caching ============


def test_get_agent_returns_cached_singleton_instances():
    a1 = get_agent("coding")
    a2 = get_agent("coding")
    assert a1 is a2
    clear_agent_cache()
    a3 = get_agent("coding")
    assert a3 is not a1
