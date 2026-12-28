"""
Centralized LLM Utilities
Handles provider resolution via ``promptmaster.providers``, safe error classification,
JSON extraction, and delimiter hardening against prompt injection.
"""
import hashlib
import logging
from typing import Any, Optional

from app.core.config import get_settings
from promptmaster.core.text_utils import (
    extract_json_object,
    sanitize_untrusted_text,
)
from promptmaster.providers.base import LLMProvider, ProviderError
from promptmaster.providers.registry import get_provider

logger = logging.getLogger(__name__)

__all__ = [
    "LLMError",
    "build_llm_cache_key",
    "classify_llm_error",
    "create_chat_llm",
    "extract_json_object",
    "extract_response_text",
    "sanitize_untrusted_text",
]


def build_llm_cache_key(model_name: Optional[str]) -> tuple[Any, ...]:
    """Compute a cache key capturing active provider config, timeouts, retries, and fallbacks."""
    ts = get_settings().resolve_toolkit_settings()
    cfg = ts.llm
    key_fp = hashlib.sha256((cfg.api_key or "").encode("utf-8")).hexdigest()[:12]
    fb_fp = tuple(
        (
            fb.provider,
            fb.base_url,
            fb.model,
            fb.timeout_seconds,
            fb.max_retries,
            hashlib.sha256((fb.api_key or "").encode("utf-8")).hexdigest()[:12],
        )
        for fb in ts.fallback_llms
    )
    return (
        cfg.provider,
        cfg.base_url,
        cfg.model,
        cfg.timeout_seconds,
        cfg.max_retries,
        model_name,
        key_fp,
        fb_fp,
    )


class LLMError(Exception):
    """Structured error raised for LLM configuration or invocation failures."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 502,
        retry_after_seconds: Optional[float] = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds


def create_chat_llm(
    model_name: Optional[str] = None,
    temperature: float = 0.3,
    max_tokens: Optional[int] = None,
) -> LLMProvider:
    """Create a configured ``LLMProvider`` backed by ``promptmaster.providers``.

    Supports any OpenAI-compatible provider (Gemini, OpenRouter, Groq, Cerebras,
    Mistral, NVIDIA, Ollama, OpenAI) plus automatic failover when
    ``LLM_FALLBACK_PROVIDERS`` is configured.
    """
    settings = get_settings()
    ts = settings.resolve_toolkit_settings()
    cfg = ts.llm
    has_configured_fallback = any(fb.is_configured for fb in ts.fallback_llms)
    if not cfg.is_configured and not has_configured_fallback:
        raise LLMError(
            code="missing_api_key",
            message=(
                "AI optimization is unavailable right now because no model provider is connected."
            ),
            status_code=503,
        )

    # Ignore Groq-specific default model names passed by BaseAgent/Supervisor
    # when running against non-Groq providers (e.g. Gemini, OpenRouter, Ollama).
    groq_defaults = (settings.primary_model, settings.secondary_model)
    if cfg.provider == "groq":
        resolved_model = model_name or cfg.model or settings.primary_model
    else:
        resolved_model = (
            model_name
            if model_name and model_name not in groq_defaults
            else cfg.model
        )

    if cfg.is_configured and resolved_model:
        cfg = cfg.model_copy(update={"model": resolved_model})

    # Keep temperature/max_tokens accepted for call-site compatibility;
    # callers pass per-request values via LLMRequest.
    _ = (temperature, max_tokens)

    return get_provider(
        purpose="default",
        config_override=cfg,
        fallback_configs=ts.fallback_llms,
    )


def classify_llm_error(exc: Exception) -> LLMError:
    """Map raw provider exceptions into safe, actionable LLMError instances."""
    if isinstance(exc, LLMError):
        return exc

    if isinstance(exc, ProviderError):
        if exc.code == "provider_not_configured":
            return LLMError(
                code="missing_api_key",
                message=exc.message,
                status_code=503,
                retry_after_seconds=exc.retry_after_seconds,
            )
        return LLMError(
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
            retry_after_seconds=exc.retry_after_seconds,
        )

    msg = str(exc)
    lower = msg.lower()

    if isinstance(exc, TimeoutError) or "timeout" in lower or "timed out" in lower:
        return LLMError(
            code="timeout",
            message="The AI provider timed out while processing your prompt. Please try again.",
            status_code=504,
        )
    if "rate limit" in lower or "429" in lower:
        return LLMError(
            code="rate_limit",
            message="The AI provider is temporarily rate-limited. Please wait a moment and try again.",
            status_code=429,
        )
    if "api_key" in lower or "api key" in lower or "401" in lower:
        return LLMError(
            code="auth_error",
            message="Authentication with the AI provider failed. Please verify the configured API key.",
            status_code=503,
        )
    if "model" in lower and ("not found" in lower or "decommissioned" in lower or "does not exist" in lower):
        return LLMError(
            code="model_unavailable",
            message="The configured AI model is currently unavailable. Please try another model.",
            status_code=503,
        )

    logger.error("Upstream LLM failure (%s): %s", type(exc).__name__, msg[:300])
    return LLMError(
        code="upstream_error",
        message="The AI provider failed to process the request. Please try again.",
        status_code=502,
    )


def extract_response_text(response: Any) -> str:
    """Safely extract text content from an LLMResponse or similar object."""
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "\n".join(parts)
    return str(content or "")
