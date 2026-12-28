"""Focused unit and regression tests for Phases 1-3 backend improvements."""
import ast
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import json
from pathlib import Path
import re
import tomllib
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
import httpx
import pytest

from app.api.routes import toolkit as toolkit_routes
from app.core.auth import verify_clerk_token
from app.core.config import Settings, get_settings
from app.core.supabase_client import SupabaseService
from app.main import app
from app.services.embeddings import EmbeddingService
from promptmaster.core.config import ProviderConfig, load_toolkit_settings, resolve_fallback_providers
from promptmaster.providers.base import ChatMessage, LLMRequest, LLMResponse, ProviderError
from promptmaster.providers.openai_compat import OpenAICompatibleProvider, _parse_retry_after
from promptmaster.providers.registry import FallbackLLMProvider, get_provider

BACKEND_ROOT = Path(__file__).resolve().parent.parent


# ============ 1. Multi-provider Failover & Retry-After ============


def test_parse_retry_after_seconds_and_http_date():
    assert _parse_retry_after(None) is None
    assert _parse_retry_after("") is None
    assert _parse_retry_after("not-a-date") is None
    assert _parse_retry_after("12") == pytest.approx(12.0)
    assert _parse_retry_after("-3") == pytest.approx(0.0)

    future = datetime.now(timezone.utc) + timedelta(seconds=30)
    parsed = _parse_retry_after(format_datetime(future, usegmt=True))
    assert parsed is not None
    assert 20.0 <= parsed <= 35.0


@pytest.mark.asyncio
async def test_openai_compat_parses_retry_after_on_429_and_503():
    cfg = ProviderConfig(
        provider="gemini",
        api_key="fake-key",
        base_url="https://example.com/v1",
        model="gemini-3.5-flash-lite",
        max_retries=0,
    )
    provider = OpenAICompatibleProvider(cfg)
    real_async_client = httpx.AsyncClient

    def make_client(status: int, retry_after: str):
        def handler(req: httpx.Request) -> httpx.Response:
            return httpx.Response(status, headers={"Retry-After": retry_after}, json={"error": {"message": "busy"}})

        def factory(*args, **kwargs):
            kwargs["transport"] = httpx.MockTransport(handler)
            return real_async_client(*args, **kwargs)

        return patch("promptmaster.providers.openai_compat.httpx.AsyncClient", side_effect=factory)

    req = LLMRequest(messages=[ChatMessage(role="user", content="hi")])

    with make_client(429, "17"):
        with pytest.raises(ProviderError) as exc_429:
            await provider.generate(req)
    assert exc_429.value.code == "rate_limit"
    assert exc_429.value.retry_after_seconds == pytest.approx(17.0)

    with make_client(503, "9"):
        with pytest.raises(ProviderError) as exc_503:
            await provider.generate(req)
    assert exc_503.value.code == "upstream_error"
    assert exc_503.value.retry_after_seconds == pytest.approx(9.0)


def test_resolve_fallback_providers_filters_unconfigured_and_duplicates(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter")
    monkeypatch.setenv("LLM_FALLBACK_PROVIDERS", "gemini, openrouter, cerebras, unknown, ollama, openrouter")

    ts = load_toolkit_settings()
    assert ts.llm.provider == "gemini"
    assert [fb.provider for fb in ts.fallback_llms] == ["openrouter", "ollama"]

    # Zero fallbacks returns plain OpenAICompatibleProvider
    monkeypatch.delenv("LLM_FALLBACK_PROVIDERS")
    plain = get_provider(purpose="default")
    assert isinstance(plain, OpenAICompatibleProvider)

    # Configured fallbacks wrap in FallbackLLMProvider
    monkeypatch.setenv("LLM_FALLBACK_PROVIDERS", "openrouter")
    wrapped = get_provider(purpose="default")
    assert isinstance(wrapped, FallbackLLMProvider)
    assert wrapped.provider_name == "gemini"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error_code,status_code",
    [
        ("rate_limit", 429),
        ("timeout", 504),
        ("upstream_error", 502),
        ("network_error", 502),
        ("auth_error", 503),
        ("model_unavailable", 502),
    ],
)
async def test_fallback_provider_fails_over_and_records_safe_metadata(error_code, status_code, caplog):
    primary = AsyncMock()
    primary.provider_name = "gemini"
    primary.model_name = "gemini-3.5-flash-lite"
    primary.is_configured = True
    primary.generate.side_effect = ProviderError(
        error_code,
        "transient failure",
        status_code=status_code,
        retry_after_seconds=5.0,
    )

    fallback = AsyncMock()
    fallback.provider_name = "openrouter"
    fallback.model_name = "deepseek/deepseek-r1:free"
    fallback.is_configured = True
    fallback.generate.return_value = LLMResponse(
        content="ok from fallback",
        provider="openrouter",
        model="deepseek/deepseek-r1:free",
        latency_ms=10.0,
    )

    chain = FallbackLLMProvider(primary=primary, fallbacks=[fallback])
    with caplog.at_level("WARNING"):
        resp = await chain.generate(LLMRequest(messages=[ChatMessage(role="user", content="hi")]))

    assert resp.provider == "openrouter"
    assert resp.content == "ok from fallback"
    assert resp.metadata["fallback_from"] == "gemini/gemini-3.5-flash-lite"
    assert "LLM failover" in caplog.text
    assert "fake" not in caplog.text

    # Explicit differing model_override must NOT silently switch providers
    with pytest.raises(ProviderError):
        await chain.generate(
            LLMRequest(messages=[ChatMessage(role="user", content="hi")], model_override="custom-model")
        )


def test_retry_after_header_propagated_on_toolkit_and_optimize_routes():
    fake_provider = AsyncMock()
    fake_provider.provider_name = "gemini"
    fake_provider.model_name = "gemini-3.5-flash-lite"
    fake_provider.is_configured = True
    fake_provider.generate.side_effect = ProviderError(
        "rate_limit",
        "Rate limited",
        status_code=429,
        retry_after_seconds=12.4,
    )

    with TestClient(app) as tc:
        with patch("app.api.routes.toolkit._toolkit_provider", return_value=fake_provider):
            r_tk = tc.post("/api/v1/toolkit/improve", json={"prompt": "test prompt"})
        assert r_tk.status_code == 429
        assert r_tk.headers.get("retry-after") == "13"

        fake_opt = {
            "error": "Rate limited",
            "error_status_code": 429,
            "error_retry_after": 7.2,
        }
        with patch("app.api.routes.prompts.run_prompt_optimization", AsyncMock(return_value=fake_opt)):
            r_opt = tc.post("/api/v1/prompts/optimize", json={"prompt": "test", "goal": "improve"})
        assert r_opt.status_code == 429
        assert r_opt.headers.get("retry-after") == "8"


# ============ 2. Non-blocking async wrappers & CLERK_AUTHORIZED_PARTIES ============


@pytest.mark.asyncio
async def test_supabase_and_auth_use_asyncio_to_thread(monkeypatch):
    mock_client = MagicMock()
    mock_exec = MagicMock(return_value=MagicMock(data=[{"id": "p1", "name": "Demo"}]))
    mock_client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute = mock_exec
    mock_client.storage.from_.return_value.list.return_value = []

    svc = SupabaseService(client=mock_client)
    thread_calls: list[object] = []

    async def fake_to_thread(fn, *args, **kwargs):
        thread_calls.append(fn)
        return fn(*args, **kwargs)

    with patch("app.core.supabase_client.asyncio.to_thread", side_effect=fake_to_thread):
        proj = await svc.get_project("p1")
        files = await svc.list_project_files("user_a", "p1")

    assert proj == {"id": "p1", "name": "Demo"}
    assert files == []
    assert len(thread_calls) == 2

    # Auth JWKS lookup uses asyncio.to_thread and enforces CLERK_AUTHORIZED_PARTIES when set
    auth_thread_calls: list[object] = []

    async def fake_auth_to_thread(fn, *args, **kwargs):
        auth_thread_calls.append(fn)
        return fn(*args, **kwargs)

    fake_jwk = MagicMock()
    fake_jwk.get_signing_key_from_jwt.return_value = MagicMock(key="fake-rsa-key")
    monkeypatch.setenv("CLERK_JWKS_URL", "https://example.clerk.accounts.dev/.well-known/jwks.json")
    get_settings.cache_clear()

    with (
        patch("app.core.auth.get_jwk_client", return_value=fake_jwk),
        patch("app.core.auth.asyncio.to_thread", side_effect=fake_auth_to_thread),
        patch("app.core.auth.jwt.decode", return_value={"sub": "user_1", "azp": "https://evil.example"}),
    ):
        # Unset CLERK_AUTHORIZED_PARTIES preserves existing behavior
        claims = await verify_clerk_token("tok")
        assert claims["sub"] == "user_1"
        assert len(auth_thread_calls) == 1

        # Set allowlist rejects mismatched azp
        monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "https://prompt-master-sepia.vercel.app")
        get_settings.cache_clear()
        with pytest.raises(HTTPException) as exc:
            await verify_clerk_token("tok")
        assert exc.value.status_code == 401

    # Matching azp succeeds
    with (
        patch("app.core.auth.get_jwk_client", return_value=fake_jwk),
        patch("app.core.auth.asyncio.to_thread", side_effect=fake_auth_to_thread),
        patch(
            "app.core.auth.jwt.decode",
            return_value={"sub": "user_1", "azp": "https://prompt-master-sepia.vercel.app"},
        ),
    ):
        claims_ok = await verify_clerk_token("tok")
        assert claims_ok["sub"] == "user_1"


# ============ 3. Free Google Gemini Embeddings ============


def test_gemini_embeddings_config_and_auto_detection(monkeypatch):
    # No keys -> unconfigured
    s_none = Settings(_env_file=None)
    assert s_none.resolved_embedding_provider == "none"
    assert s_none.is_embedding_configured is False

    # GEMINI_API_KEY only -> auto selects Gemini
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeGeminiKey")
    get_settings.cache_clear()
    s_auto_gem = get_settings()
    assert s_auto_gem.resolved_embedding_provider == "gemini"
    assert s_auto_gem.resolved_embedding_base_url == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert s_auto_gem.resolved_embedding_model == "gemini-embedding-001"
    assert s_auto_gem.is_embedding_configured is True

    # Both OPENAI_API_KEY and GEMINI_API_KEY -> auto prefers OpenAI
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake-openai")
    get_settings.cache_clear()
    s_auto_oai = get_settings()
    assert s_auto_oai.resolved_embedding_provider == "openai"
    assert s_auto_oai.resolved_embedding_model == "text-embedding-3-small"

    # Explicit EMBEDDING_PROVIDER=gemini overrides OpenAI
    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    get_settings.cache_clear()
    s_explicit_gem = get_settings()
    assert s_explicit_gem.resolved_embedding_provider == "gemini"
    assert s_explicit_gem.resolved_embedding_api_key == "AIzaFakeGeminiKey"

    # EMBEDDING_PROVIDER=none disables even when GEMINI_API_KEY is present
    monkeypatch.setenv("EMBEDDING_PROVIDER", "none")
    get_settings.cache_clear()
    s_disabled = get_settings()
    assert s_disabled.is_embedding_configured is False


@pytest.mark.asyncio
async def test_gemini_embedding_service_sends_model_and_dimensions(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeGeminiKey")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    monkeypatch.setenv("EMBEDDING_DIMENSION", "4")
    get_settings.cache_clear()

    captured: dict = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["url"] = str(req.url)
        captured["body"] = json.loads(req.content.decode("utf-8"))
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.1, 0.2, 0.3, 0.4]}]})

    real_async_client = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_async_client(*args, **kwargs)

    svc = EmbeddingService()
    assert svc.is_available is True
    with patch("app.services.embeddings.httpx.AsyncClient", side_effect=factory):
        vecs = await svc.embed_texts(["hello world"])

    assert captured["url"] == "https://generativelanguage.googleapis.com/v1beta/openai/embeddings"
    assert captured["body"]["model"] == "gemini-embedding-001"
    assert captured["body"]["dimensions"] == 4
    assert vecs == [[0.1, 0.2, 0.3, 0.4]]


# ============ 4. Security: CORS, Rate Limiting, /health ============


def test_default_cors_strips_localhost_when_debug_false(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    s_prod = Settings(_env_file=None, debug=False)
    assert all("localhost" not in o and "127.0.0.1" not in o for o in s_prod.cors_origins_list)
    assert "https://prompt-master-sepia.vercel.app" in s_prod.cors_origins_list

    s_dev = Settings(_env_file=None, debug=True)
    assert "http://localhost:3000" in s_dev.cors_origins_list

    # Explicit CORS_ORIGINS respected verbatim even when DEBUG=false
    s_explicit = Settings(_env_file=None, debug=False, cors_origins="http://localhost:3000,https://custom.app")
    assert s_explicit.cors_origins_list == ["http://localhost:3000", "https://custom.app"]


def test_toolkit_read_routes_have_rate_limit_decorators():
    expected_handlers = [
        toolkit_routes.api_lint_prompt,
        toolkit_routes.api_list_rubrics,
        toolkit_routes.api_list_templates,
        toolkit_routes.api_render_template,
        toolkit_routes.api_knowledge,
        toolkit_routes.api_knowledge_sources,
        toolkit_routes.api_knowledge_doc,
    ]
    route_limits = {
        **toolkit_routes.limiter._route_limits,
        **toolkit_routes.limiter._dynamic_route_limits,
    }
    for fn in expected_handlers:
        key = f"{fn.__module__}.{fn.__name__}"
        assert key in route_limits, f"Missing rate limit decorator on {key}"

    # Verify runtime 429 enforcement when enabled
    old_enabled = toolkit_routes.limiter.enabled
    toolkit_routes.limiter.enabled = True
    toolkit_routes.limiter.reset()
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setenv("RATE_LIMIT_TOOLKIT_READ", "2/minute")
    get_settings.cache_clear()
    try:
        with TestClient(app) as tc:
            assert tc.get("/api/v1/toolkit/rubrics").status_code == 200
            assert tc.get("/api/v1/toolkit/rubrics").status_code == 200
            assert tc.get("/api/v1/toolkit/rubrics").status_code == 429
    finally:
        toolkit_routes.limiter.enabled = old_enabled
        toolkit_routes.limiter.reset()
        monkeypatch.undo()
        get_settings.cache_clear()


# ============ 5. Architecture & Dependency Parity Checks ============


def test_langgraph_active_and_legacy_langchain_wrappers_retired():
    banned = {"langchain", "langchain_groq", "langchain_openai", "langchain_community", "langchain_core"}
    violations: list[str] = []
    langgraph_found = False
    for pkg in ("app", "promptmaster"):
        for py_file in (BACKEND_ROOT / pkg).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        if top in banned:
                            violations.append(f"{py_file.relative_to(BACKEND_ROOT)}:{node.lineno} import {alias.name}")
                        if top == "langgraph":
                            langgraph_found = True
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    if top in banned:
                        violations.append(f"{py_file.relative_to(BACKEND_ROOT)}:{node.lineno} from {node.module}")
                    if top == "langgraph":
                        langgraph_found = True
    assert violations == []
    assert langgraph_found is True

    from app.graph import build_graph, get_graph

    graph = build_graph()
    assert set(graph.nodes) >= {"supervisor", "rag", "coding_agent", "creative_agent", "analyst_agent", "general_agent"}
    assert get_graph() is not None


def test_pyproject_and_requirements_version_parity():
    def normalize(spec: str) -> tuple[str, str]:
        m = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^\]]+\])?(.*)$", spec.strip())
        assert m, f"Could not parse requirement: {spec}"
        return m.group(1).lower().replace("_", "-"), m.group(2).strip()

    req_map: dict[str, str] = {}
    for line in (BACKEND_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        name, ver = normalize(line)
        req_map[name] = ver

    # Retired LangChain wrapper packages must stay absent; standalone langgraph is kept
    for retired in ("langchain", "langchain-groq", "langchain-openai", "langchain-community"):
        assert retired not in req_map
    assert "langgraph" in req_map

    pyproject = tomllib.loads((BACKEND_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    py_specs: list[str] = list(pyproject["project"]["dependencies"])
    for extra in ("mcp", "web"):
        py_specs.extend(pyproject["project"]["optional-dependencies"][extra])

    py_map: dict[str, str] = {}
    for spec in py_specs:
        name, ver = normalize(spec)
        py_map[name] = ver

    for key_dep in (
        "fastapi",
        "uvicorn",
        "python-multipart",
        "python-dotenv",
        "langgraph",
        "mcp",
        "sse-starlette",
        "supabase",
        "pgvector",
        "httpx",
        "slowapi",
        "pyjwt",
        "pydantic",
        "pydantic-settings",
    ):
        assert key_dep in req_map, f"{key_dep} missing from requirements.txt"
        assert key_dep in py_map, f"{key_dep} missing from pyproject.toml"
        assert py_map[key_dep] == req_map[key_dep], (
            f"Version mismatch for {key_dep}: pyproject={py_map[key_dep]!r} vs requirements={req_map[key_dep]!r}"
        )
