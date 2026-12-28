"""Unit tests for free LLM provider auto-detection, redaction, overrides, and legacy LLM factory."""
from io import BytesIO
import os
from unittest.mock import AsyncMock
import uuid

from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.auth import ClerkUser, clerk_user_id_to_uuid, get_current_user
from app.core.config import Settings, get_settings
from app.core.llm import LLMError, create_chat_llm
from app.core.supabase_client import get_supabase_service
from app.main import app
from promptmaster import __version__
from promptmaster.analysis.linter import lint_prompt
from promptmaster.core.config import (
    DEFAULT_BASE_URLS,
    DEFAULT_MODELS,
    ProviderConfig,
    load_env_file,
    load_toolkit_settings,
)
from promptmaster.mcp_server.server import build_http_app, create_mcp_server
from promptmaster.providers.base import ChatMessage, LLMRequest
from promptmaster.providers.openai_compat import OpenAICompatibleProvider

_PROVIDER_ENV_VARS = (
    "LLM_PROVIDER",
    "LLM_API_KEY",
    "LLM_BASE_URL",
    "LLM_MODEL",
    "LLM_FALLBACK_PROVIDERS",
    "LLM_TIMEOUT_SECONDS",
    "LLM_MAX_RETRIES",
    "EVAL_LLM_PROVIDER",
    "EVAL_LLM_API_KEY",
    "EVAL_LLM_BASE_URL",
    "EVAL_LLM_MODEL",
    "EVAL_LLM_TIMEOUT_SECONDS",
    "EVAL_LLM_MAX_RETRIES",
    "TEST_LLM_PROVIDER",
    "TEST_LLM_API_KEY",
    "TEST_LLM_BASE_URL",
    "TEST_LLM_MODEL",
    "TEST_LLM_TIMEOUT_SECONDS",
    "TEST_LLM_MAX_RETRIES",
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "GROQ_API_KEY",
    "CEREBRAS_API_KEY",
    "MISTRAL_API_KEY",
    "NVIDIA_API_KEY",
    "OPENAI_API_KEY",
    "PRIMARY_MODEL",
    "SECONDARY_MODEL",
    "MCP_AUTH_TOKEN",
    "PM_MAX_INPUT_CHARS",
)


@pytest.fixture(autouse=True)
def clear_provider_env(monkeypatch):
    """Isolate every test from host LLM environment variables."""
    for name in _PROVIDER_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_gemini_api_key_autodetects(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    cfg = load_toolkit_settings().llm
    assert cfg.provider == "gemini"
    assert cfg.model == "gemini-3.5-flash-lite"
    assert cfg.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"
    assert cfg.is_configured is True


def test_openrouter_api_key_autodetects(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter-key")
    cfg = load_toolkit_settings().llm
    assert cfg.provider == "openrouter"
    assert cfg.model == "deepseek/deepseek-r1:free"
    assert cfg.base_url == "https://openrouter.ai/api/v1"
    assert cfg.is_configured is True


def test_groq_api_key_autodetects_current_free_model(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-groq-key")
    cfg = load_toolkit_settings().llm
    assert cfg.provider == "groq"
    assert cfg.model == "openai/gpt-oss-120b"
    assert cfg.base_url == "https://api.groq.com/openai/v1"
    assert cfg.is_configured is True


@pytest.mark.parametrize(
    ("env_var", "expected_provider"),
    [
        ("CEREBRAS_API_KEY", "cerebras"),
        ("MISTRAL_API_KEY", "mistral"),
        ("NVIDIA_API_KEY", "nvidia"),
    ],
)
def test_other_free_provider_keys_autodetect(monkeypatch, env_var, expected_provider):
    monkeypatch.setenv(env_var, f"fake-{expected_provider}-key")
    cfg = load_toolkit_settings().llm
    assert cfg.provider == expected_provider
    assert cfg.model == DEFAULT_MODELS[expected_provider]
    assert cfg.base_url == DEFAULT_BASE_URLS[expected_provider]
    assert cfg.is_configured is True


def test_ollama_configured_without_api_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    cfg = load_toolkit_settings().llm
    assert cfg.provider == "ollama"
    assert cfg.api_key is None
    assert cfg.base_url == "http://localhost:11434/v1"
    assert cfg.model == "llama3.1"
    assert cfg.is_configured is True


@pytest.mark.parametrize(
    ("env_var", "placeholder"),
    [
        ("GEMINI_API_KEY", "your_gemini_api_key_here"),
        ("GROQ_API_KEY", "your_groq_api_key_here"),
        ("OPENROUTER_API_KEY", "your_openrouter_api_key_here"),
        ("CEREBRAS_API_KEY", "your_cerebras_api_key_here"),
        ("MISTRAL_API_KEY", "your_mistral_api_key_here"),
        ("NVIDIA_API_KEY", "your_nvidia_api_key_here"),
        ("GEMINI_API_KEY", "   "),
        ("GROQ_API_KEY", ""),
    ],
)
def test_placeholder_and_blank_keys_stay_unconfigured(monkeypatch, env_var, placeholder):
    monkeypatch.setenv(env_var, placeholder)
    cfg = load_toolkit_settings().llm
    assert cfg.provider == "unconfigured"
    assert cfg.api_key is None
    assert cfg.is_configured is False


def test_base_url_trailing_slash_is_stripped(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    cfg = load_toolkit_settings().llm
    assert cfg.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"


def test_public_summary_never_leaks_api_key(monkeypatch):
    secret = "fake-super-secret-token-value"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    summary = load_toolkit_settings().llm.public_summary()
    assert summary == {
        "provider": "gemini",
        "model": "gemini-3.5-flash-lite",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "configured": True,
    }
    assert "api_key" not in summary
    assert secret not in str(summary)


def test_eval_and_test_llm_overrides(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    monkeypatch.setenv("GROQ_API_KEY", "fake-groq-key")

    # Same-provider model override inherits base key and URL
    monkeypatch.setenv("EVAL_LLM_MODEL", "gemini-2.5-pro")
    # Cross-provider override resolves its own provider key and defaults
    monkeypatch.setenv("TEST_LLM_PROVIDER", "groq")
    monkeypatch.setenv("TEST_LLM_MODEL", "openai/gpt-oss-20b")

    settings = load_toolkit_settings()
    assert settings.llm.provider == "gemini"
    assert settings.llm.model == "gemini-3.5-flash-lite"

    assert settings.eval_llm.provider == "gemini"
    assert settings.eval_llm.api_key == "fake-gemini-key"
    assert settings.eval_llm.model == "gemini-2.5-pro"
    assert settings.eval_llm.is_configured is True

    assert settings.test_llm.provider == "groq"
    assert settings.test_llm.api_key == "fake-groq-key"
    assert settings.test_llm.base_url == "https://api.groq.com/openai/v1"
    assert settings.test_llm.model == "openai/gpt-oss-20b"
    assert settings.test_llm.is_configured is True


# ============ Legacy app/core/llm.py compatibility ============

def test_legacy_create_chat_llm_supports_gemini_without_groq_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    settings = get_settings()
    assert settings.is_llm_configured is True

    # Simulate BaseAgent/Supervisor passing default Groq model names
    llm = create_chat_llm(model_name=settings.primary_model, temperature=0.2)
    assert isinstance(llm, OpenAICompatibleProvider)
    assert llm.provider_name == "gemini"
    assert llm.model_name == "gemini-3.5-flash-lite"
    assert llm.config.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"

    supervisor_llm = create_chat_llm(model_name=settings.secondary_model, temperature=0.0, max_tokens=256)
    assert isinstance(supervisor_llm, OpenAICompatibleProvider)
    assert supervisor_llm.model_name == "gemini-3.5-flash-lite"


def test_legacy_create_chat_llm_supports_ollama_zero_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    llm = create_chat_llm(temperature=0.0)
    assert isinstance(llm, OpenAICompatibleProvider)
    assert llm.provider_name == "ollama"
    assert llm.model_name == "llama3.1"
    assert llm.config.base_url == "http://localhost:11434/v1"


def test_legacy_create_chat_llm_preserves_groq_client(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake-groq-key")
    llm = create_chat_llm(temperature=0.3)
    assert isinstance(llm, OpenAICompatibleProvider)
    assert llm.provider_name == "groq"
    assert llm.model_name == "openai/gpt-oss-120b"


def test_legacy_create_chat_llm_raises_503_when_unconfigured():
    with pytest.raises(LLMError) as exc_info:
        create_chat_llm()
    assert exc_info.value.code == "missing_api_key"
    assert exc_info.value.status_code == 503


# ============ Adversarial Review Regressions ============

def test_openai_api_key_not_implicitly_promoted_to_chat(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake-openai-embeddings-key")
    cfg = load_toolkit_settings().llm
    assert cfg.provider == "unconfigured"
    assert cfg.is_configured is False

    # Explicit opt-in with LLM_PROVIDER=openai still works
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    explicit = load_toolkit_settings().llm
    assert explicit.provider == "openai"
    assert explicit.model == "gpt-4o-mini"
    assert explicit.is_configured is True


def test_defensive_numeric_env_parsing(monkeypatch):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "not-a-number")
    monkeypatch.setenv("LLM_MAX_RETRIES", "99")
    monkeypatch.setenv("PM_MAX_INPUT_CHARS", "-10")
    ts = load_toolkit_settings()
    assert ts.llm.timeout_seconds == 45.0
    assert ts.llm.max_retries == 5
    assert ts.max_input_chars == 50_000

    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "0")
    monkeypatch.setenv("LLM_MAX_RETRIES", "bad")
    ts2 = load_toolkit_settings()
    assert ts2.llm.timeout_seconds == 45.0
    assert ts2.llm.max_retries == 2


def test_dotenv_loaded_into_toolkit_status_and_os_env_wins(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GEMINI_API_KEY=fake-from-dotenv\nLLM_MODEL=gemini-3.5-flash-lite\n",
        encoding="utf-8",
    )
    settings_from_file = Settings(_env_file=env_file)
    monkeypatch.setattr("app.api.routes.toolkit.get_settings", lambda: settings_from_file)

    with TestClient(app) as tc:
        r = tc.get("/api/v1/toolkit/status")
        assert r.status_code == 200
        assert r.json()["llm"]["provider"] == "gemini"
        assert r.json()["llm"]["configured"] is True

        # Process os.environ always overrides .env
        monkeypatch.setenv("LLM_PROVIDER", "openrouter")
        monkeypatch.setenv("OPENROUTER_API_KEY", "fake-env-override")
        monkeypatch.setenv("LLM_MODEL", "deepseek/deepseek-r1:free")
        r2 = tc.get("/api/v1/toolkit/status")
        assert r2.status_code == 200
        assert r2.json()["llm"]["provider"] == "openrouter"
        assert r2.json()["llm"]["model"] == "deepseek/deepseek-r1:free"


def test_health_exposes_llm_configured(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    with TestClient(app) as tc:
        resp = tc.get("/health")
        assert resp.status_code == 200
        services = resp.json()["services"]
        assert services["llm_configured"] is True
        assert "groq_configured" not in services


def test_analyze_only_returns_503_when_unconfigured():
    with TestClient(app) as tc:
        resp = tc.post(
            "/api/v1/prompts/analyze-only",
            json={"prompt": "Write a parser", "goal": "Parse CSV"},
        )
        assert resp.status_code == 503


@pytest.mark.asyncio
async def test_mcp_health_unconditional_and_12_resources(monkeypatch):
    server = create_mcp_server()
    resources = await server.list_resources()
    uris = {str(r.uri) for r in resources}
    assert "promptmaster://knowledge/multimodal-prompting" in uris
    assert len(uris) == 12

    # Unauthenticated GET /health returns 200 with NO MCP_AUTH_TOKEN set
    http_no_auth = build_http_app(host="127.0.0.1")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=http_no_auth), base_url="http://test"
    ) as client:
        r_health = await client.get("/health")
        assert r_health.status_code == 200
        assert r_health.json() == {
            "status": "healthy",
            "service": "prompt-master-mcp",
            "version": __version__,
        }

    # Unauthenticated GET /health still returns 200 WITH MCP_AUTH_TOKEN set; /mcp returns 401
    monkeypatch.setenv("MCP_AUTH_TOKEN", "fake-mcp-token")
    http_with_auth = build_http_app(host="127.0.0.1")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=http_with_auth), base_url="http://test"
    ) as client:
        r_health = await client.get("/health")
        assert r_health.status_code == 200
        assert (await client.post("/mcp")).status_code == 401


@pytest.mark.asyncio
async def test_response_format_downgrade_works_with_zero_retries(monkeypatch):
    calls: list[dict] = []

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            calls.append(dict(json or {}))
            if len(calls) == 1:
                return httpx.Response(400, json={"error": {"message": "response_format unsupported"}})
            return httpx.Response(
                200,
                json={
                    "model": "test-model",
                    "choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}],
                },
            )

    monkeypatch.setattr("promptmaster.providers.openai_compat.httpx.AsyncClient", lambda **kw: FakeClient())
    provider = OpenAICompatibleProvider(
        ProviderConfig(
            provider="gemini",
            api_key="fake-key",
            base_url="https://example.com/v1",
            model="test-model",
            max_retries=0,
        )
    )
    resp = await provider.generate(
        LLMRequest(messages=[ChatMessage(role="user", content="hi")], response_format_json=True)
    )
    assert len(calls) == 2
    assert "response_format" in calls[0]
    assert "response_format" not in calls[1]
    assert resp.content == '{"ok": true}'


def test_streaming_upload_rejects_oversized_file_with_413(monkeypatch):
    user = ClerkUser(id="user_cap", email="cap@example.com", first_name="Cap")
    pid = str(uuid.uuid4())
    sb = AsyncMock()
    sb.get_project.return_value = {"id": pid, "name": "Cap", "user_id": clerk_user_id_to_uuid(user.id)}

    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    get_settings.cache_clear()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_supabase_service] = lambda: sb
    try:
        with TestClient(app) as tc:
            oversized = BytesIO(b"a" * (1024 * 1024 + 128))
            resp = tc.post(
                f"/api/v1/projects/{pid}/upload",
                files={"file": ("huge.txt", oversized, "text/plain")},
            )
            assert resp.status_code == 413
            assert "1 MB" in resp.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_agent_llm_cache_invalidates_on_env_rotation(monkeypatch):
    from app.agents import get_agent

    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key-one")
    get_settings.cache_clear()
    agent = get_agent("general")
    first_llm = agent.llm
    assert isinstance(first_llm, OpenAICompatibleProvider)
    assert first_llm.provider_name == "gemini"
    assert first_llm.model_name == "gemini-3.5-flash-lite"

    # Rotate provider/key without recreating agent instance
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "fake-groq-key-two")
    get_settings.cache_clear()
    second_llm = agent.llm
    assert isinstance(second_llm, OpenAICompatibleProvider)
    assert second_llm.provider_name == "groq"
    assert second_llm is not first_llm


def test_load_env_file_does_not_override_os_environ(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GEMINI_API_KEY=fake-from-env-file\nLLM_MODEL=gemini-3.5-flash-lite\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_MODEL", "gemini-2.5-pro")
    try:
        assert load_env_file(env_file) is True
        # Missing var loaded from .env; existing os.environ var preserved
        assert os.environ.get("GEMINI_API_KEY") == "fake-from-env-file"
        assert os.environ.get("LLM_MODEL") == "gemini-2.5-pro"
    finally:
        os.environ.pop("GEMINI_API_KEY", None)


def test_linter_recognizes_plural_bullets_output_spec():
    report = lint_prompt("Summarize the release notes in 3 concise bullets.")
    rules = {f.rule for f in report.findings}
    assert "missing_output_spec" not in rules
    assert report.has_output_spec is True
