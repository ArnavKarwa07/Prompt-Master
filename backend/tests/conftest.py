"""Shared pytest fixtures and clean environment defaults."""
import os
import sys
from pathlib import Path

import pytest

# Ensure backend root is importable
BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Disable live rate limiting and clear any real credentials in unit tests
os.environ["RATE_LIMIT_ENABLED"] = "false"
_ISOLATED_ENV_VARS = (
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "GROQ_API_KEY",
    "CEREBRAS_API_KEY",
    "MISTRAL_API_KEY",
    "NVIDIA_API_KEY",
    "OPENAI_API_KEY",
    "LLM_PROVIDER",
    "LLM_API_KEY",
    "LLM_BASE_URL",
    "LLM_MODEL",
    "LLM_FALLBACK_PROVIDERS",
    "EVAL_LLM_PROVIDER",
    "EVAL_LLM_API_KEY",
    "EVAL_LLM_BASE_URL",
    "EVAL_LLM_MODEL",
    "TEST_LLM_PROVIDER",
    "TEST_LLM_API_KEY",
    "TEST_LLM_BASE_URL",
    "TEST_LLM_MODEL",
    "EMBEDDING_PROVIDER",
    "EMBEDDING_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_KEY",
    "CLERK_JWKS_URL",
    "CLERK_ISSUER",
    "CLERK_AUTHORIZED_PARTIES",
)
for _var in _ISOLATED_ENV_VARS:
    os.environ.pop(_var, None)

from app.agents import clear_agent_cache  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.graph.rag_node import reset_rag_node  # noqa: E402
from app.graph.supervisor import reset_supervisor  # noqa: E402

# Prevent a developer's local backend/.env from leaking into unit tests.
Settings.model_config["env_file"] = None


@pytest.fixture(autouse=True)
def reset_singletons(monkeypatch):
    """Reset cached settings, isolate credentials, and reset singletons around every test."""
    for var in _ISOLATED_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()
    clear_agent_cache()
    reset_supervisor()
    reset_rag_node()
    yield
    get_settings.cache_clear()
    clear_agent_cache()
    reset_supervisor()
    reset_rag_node()
