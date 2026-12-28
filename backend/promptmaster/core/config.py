"""
Core configuration for Prompt Master toolkit.

Independent of FastAPI, Supabase, Clerk, or any web frontend.
Supports any OpenAI-compatible provider via LLM_* variables, with automatic
convenience detection for GEMINI_API_KEY, OPENROUTER_API_KEY, GROQ_API_KEY,
CEREBRAS_API_KEY, MISTRAL_API_KEY, NVIDIA_API_KEY, OPENAI_API_KEY, and
zero-key local Ollama.
"""
from functools import lru_cache
import math
import os
from pathlib import Path
from typing import Mapping, Optional

from pydantic import BaseModel, Field


def _clean(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    placeholders = {
        "your_groq_api_key_here",
        "your_openai_api_key_here",
        "your_gemini_api_key_here",
        "your_openrouter_api_key_here",
        "your_cerebras_api_key_here",
        "your_mistral_api_key_here",
        "your_nvidia_api_key_here",
        "your_together_api_key_here",
        "your_llm_api_key_here",
        "your_api_key_here",
    }
    if stripped.lower() in placeholders:
        return None
    return stripped


DEFAULT_BASE_URLS: dict[str, str] = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
    "groq": "https://api.groq.com/openai/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "nvidia": "https://integrate.api.nvidia.com/v1",
    "openai": "https://api.openai.com/v1",
    "together": "https://api.together.xyz/v1",
    "ollama": "http://localhost:11434/v1",
    "openai_compatible": "https://api.openai.com/v1",
}

DEFAULT_MODELS: dict[str, str] = {
    "gemini": "gemini-3.5-flash-lite",
    "openrouter": "deepseek/deepseek-r1:free",
    # Groq retired Llama 3.1/3.3 from its free/dev tier in Aug 2026;
    # current free-tier replacements are openai/gpt-oss-120b and openai/gpt-oss-20b.
    "groq": "openai/gpt-oss-120b",
    "cerebras": "llama-3.3-70b",
    "mistral": "mistral-small-latest",
    "nvidia": "meta/llama-3.3-70b-instruct",
    "openai": "gpt-4o-mini",
    "together": "meta-llama/Llama-3.3-70B-Instruct-Turbo",
    "ollama": "llama3.1",
    "openai_compatible": "gpt-4o-mini",
}

def _parse_positive_float(raw: Optional[str], default: float) -> float:
    if raw is None:
        return default
    try:
        value = float(raw)
    except (ValueError, TypeError):
        return default
    return value if (math.isfinite(value) and value > 0) else default


def _parse_bounded_int(
    raw: Optional[str],
    default: int,
    min_value: int,
    max_value: Optional[int] = None,
) -> int:
    if raw is None:
        return default
    try:
        value = int(raw)
    except (ValueError, TypeError):
        return default
    if value < min_value:
        return default
    if max_value is not None and value > max_value:
        return max_value
    return value


_PROVIDER_KEY_ENVS: list[tuple[str, str]] = [
    ("gemini", "GEMINI_API_KEY"),
    ("openrouter", "OPENROUTER_API_KEY"),
    ("groq", "GROQ_API_KEY"),
    ("cerebras", "CEREBRAS_API_KEY"),
    ("mistral", "MISTRAL_API_KEY"),
    ("nvidia", "NVIDIA_API_KEY"),
]

# OpenAI is intentionally excluded from implicit auto-detection so an
# OPENAI_API_KEY set solely for embeddings never unexpectedly bills chat calls.
# Users who want OpenAI chat must opt in explicitly via LLM_PROVIDER=openai.
_EXPLICIT_PROVIDER_KEY_ENVS: dict[str, str] = {
    **dict(_PROVIDER_KEY_ENVS),
    "openai": "OPENAI_API_KEY",
    "together": "TOGETHER_API_KEY",
}


class ProviderConfig(BaseModel):
    """Resolved connection configuration for an LLM inference call."""

    provider: str = "unconfigured"
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None
    timeout_seconds: float = Field(default=45.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)

    @property
    def is_configured(self) -> bool:
        if self.provider == "unconfigured" or not self.base_url or not self.model:
            return False
        if self.provider == "ollama":
            return True
        return bool(self.api_key)

    def public_summary(self) -> dict[str, object]:
        """Non-secret summary safe for responses and logs."""
        return {
            "provider": self.provider,
            "model": self.model,
            "base_url": self.base_url,
            "configured": self.is_configured,
        }


class ToolkitSettings(BaseModel):
    """Toolkit-wide settings read from environment variables."""

    llm: ProviderConfig
    eval_llm: ProviderConfig
    test_llm: ProviderConfig
    fallback_llms: list[ProviderConfig] = Field(default_factory=list)
    mcp_auth_token: Optional[str] = None
    max_input_chars: int = 50_000


def resolve_provider_config(
    prefix: str = "LLM",
    env: Optional[Mapping[str, Optional[str]]] = None,
) -> ProviderConfig:
    """Resolve provider config from env using LLM_* (or EVAL_LLM_*/TEST_LLM_*).

    Pass ``env`` to resolve against a custom mapping (e.g. FastAPI Settings)
    without mutating ``os.environ``.
    """
    getenv = env.get if env is not None else os.getenv

    provider_raw = _clean(getenv(f"{prefix}_PROVIDER"))
    api_key = _clean(getenv(f"{prefix}_API_KEY"))
    base_url = _clean(getenv(f"{prefix}_BASE_URL"))
    model = _clean(getenv(f"{prefix}_MODEL"))

    timeout_str = _clean(getenv(f"{prefix}_TIMEOUT_SECONDS")) or _clean(
        getenv("LLM_TIMEOUT_SECONDS")
    )
    retries_str = _clean(getenv(f"{prefix}_MAX_RETRIES")) or _clean(
        getenv("LLM_MAX_RETRIES")
    )
    timeout_seconds = _parse_positive_float(timeout_str, 45.0)
    max_retries = _parse_bounded_int(retries_str, 2, min_value=0, max_value=5)

    if prefix != "LLM":
        base_cfg = resolve_provider_config("LLM", env=env)
        provider = (provider_raw or base_cfg.provider).lower()
        same_endpoint = not base_url or base_url.rstrip("/") == base_cfg.base_url
        resolved_key = api_key or (
            base_cfg.api_key if (provider == base_cfg.provider and same_endpoint) else None
        )
        if not resolved_key:
            env_lookup = _EXPLICIT_PROVIDER_KEY_ENVS.get(provider)
            if env_lookup:
                resolved_key = _clean(getenv(env_lookup))
        resolved_url = base_url or (
            base_cfg.base_url
            if provider == base_cfg.provider
            else DEFAULT_BASE_URLS.get(provider)
        )
        if resolved_url:
            resolved_url = resolved_url.rstrip("/")
        resolved_model = model or (
            base_cfg.model
            if provider == base_cfg.provider
            else DEFAULT_MODELS.get(provider)
        )
        return ProviderConfig(
            provider=provider,
            api_key=resolved_key,
            base_url=resolved_url,
            model=resolved_model,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
        )

    if not provider_raw:
        if api_key:
            provider = "openai_compatible" if base_url else "openai"
        elif base_url and "11434" in base_url:
            provider = "ollama"
        else:
            provider = "unconfigured"
            for preset_name, env_var in _PROVIDER_KEY_ENVS:
                found_key = _clean(getenv(env_var))
                if found_key:
                    provider = preset_name
                    api_key = found_key
                    if preset_name == "groq":
                        model = model or _clean(getenv("PRIMARY_MODEL"))
                    break
    else:
        provider = provider_raw.lower()
        if not api_key:
            env_lookup = _EXPLICIT_PROVIDER_KEY_ENVS.get(provider)
            if env_lookup:
                api_key = _clean(getenv(env_lookup))
            if provider == "groq":
                model = model or _clean(getenv("PRIMARY_MODEL"))

    resolved_url = base_url or DEFAULT_BASE_URLS.get(provider)
    if resolved_url:
        resolved_url = resolved_url.rstrip("/")
    resolved_model = model or DEFAULT_MODELS.get(provider)

    return ProviderConfig(
        provider=provider,
        api_key=api_key,
        base_url=resolved_url,
        model=resolved_model,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
    )


_resolve_provider_config = resolve_provider_config


def resolve_fallback_providers(
    primary: Optional[ProviderConfig] = None,
    env: Optional[Mapping[str, Optional[str]]] = None,
) -> list[ProviderConfig]:
    """Resolve ordered fallback ProviderConfigs from LLM_FALLBACK_PROVIDERS.

    Accepts a comma-separated list of provider names (e.g. ``openrouter,cerebras,mistral``).
    Only includes providers with valid credentials (or zero-key ``ollama``), and skips
    duplicates of the primary ``(provider, base_url, model)``.
    """
    getenv = env.get if env is not None else os.getenv
    raw_list = _clean(getenv("LLM_FALLBACK_PROVIDERS"))
    if not raw_list:
        return []

    base_primary = primary if primary is not None else resolve_provider_config("LLM", env=env)
    timeout_seconds = _parse_positive_float(_clean(getenv("LLM_TIMEOUT_SECONDS")), base_primary.timeout_seconds)
    max_retries = _parse_bounded_int(_clean(getenv("LLM_MAX_RETRIES")), base_primary.max_retries, min_value=0, max_value=5)

    seen: set[tuple[str, Optional[str], Optional[str]]] = set()
    if base_primary.is_configured:
        seen.add((base_primary.provider, base_primary.base_url, base_primary.model))

    fallbacks: list[ProviderConfig] = []
    for item in raw_list.split(","):
        name = item.strip().lower()
        if not name or name not in DEFAULT_BASE_URLS:
            continue

        key_env = _EXPLICIT_PROVIDER_KEY_ENVS.get(name)
        api_key = _clean(getenv(key_env)) if key_env else None
        base_url = DEFAULT_BASE_URLS[name].rstrip("/")
        model = DEFAULT_MODELS.get(name)
        if name == "groq":
            model = _clean(getenv("PRIMARY_MODEL")) or model

        cfg = ProviderConfig(
            provider=name,
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
        )
        if not cfg.is_configured:
            continue

        identity = (cfg.provider, cfg.base_url, cfg.model)
        if identity in seen:
            continue
        seen.add(identity)
        fallbacks.append(cfg)

    return fallbacks


def load_env_file(path: Optional[Path | str] = None) -> bool:
    """Best-effort ``.env`` loader for standalone CLI/MCP entry points.

    Uses ``python-dotenv`` when installed (gracefully no-ops otherwise) and
    never overrides variables already set in ``os.environ``. When ``path`` is
    omitted, checks ``<cwd>/.env`` and ``backend/.env``.
    """
    try:
        from dotenv import load_dotenv
    except ImportError:
        return False

    if path is not None:
        candidates = [Path(path)]
    else:
        candidates = [Path.cwd() / ".env", Path(__file__).resolve().parents[2] / ".env"]

    loaded = False
    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if candidate.is_file():
            load_dotenv(candidate, override=False)
            loaded = True
    return loaded


def load_toolkit_settings(
    env: Optional[Mapping[str, Optional[str]]] = None,
) -> ToolkitSettings:
    """Load current toolkit settings from process environment or custom mapping."""
    getenv = env.get if env is not None else os.getenv
    primary_llm = resolve_provider_config("LLM", env=env)
    return ToolkitSettings(
        llm=primary_llm,
        eval_llm=resolve_provider_config("EVAL_LLM", env=env),
        test_llm=resolve_provider_config("TEST_LLM", env=env),
        fallback_llms=resolve_fallback_providers(primary=primary_llm, env=env),
        mcp_auth_token=_clean(getenv("MCP_AUTH_TOKEN")),
        max_input_chars=_parse_bounded_int(_clean(getenv("PM_MAX_INPUT_CHARS")), 50_000, min_value=1),
    )


@lru_cache(maxsize=1)
def get_toolkit_settings() -> ToolkitSettings:
    """Cached toolkit settings loader (call cache_clear() in tests)."""
    return load_toolkit_settings()
