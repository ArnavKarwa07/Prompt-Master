"""
Centralized LLM Utilities
Handles provider resolution via ``promptmaster.providers``, safe error classification,
JSON extraction, and delimiter hardening against prompt injection.
"""
import json
import logging
import re
from typing import Any, Optional

from app.core.config import get_settings
from promptmaster.providers.base import LLMProvider, ProviderError
from promptmaster.providers.registry import get_provider

logger = logging.getLogger(__name__)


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
    exc_type = type(exc).__name__.lower()

    if "rate limit" in lower or "429" in lower or "ratelimit" in exc_type:
        return LLMError(
            code="rate_limit",
            message="The AI provider is temporarily rate-limited. Please wait a moment and try again.",
            status_code=429,
        )
    if "timeout" in lower or "timed out" in lower or "timeout" in exc_type:
        return LLMError(
            code="timeout",
            message="The AI provider timed out while processing your prompt. Please try again.",
            status_code=504,
        )
    if "api_key" in lower or "api key" in lower or "401" in lower or "authentication" in exc_type:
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


def _find_balanced_json_object(text: str) -> Optional[str]:
    """Extract the first balanced top-level JSON object respecting strings and escapes."""
    start = text.find("{")
    if start == -1:
        return None

    depth = 0
    in_string = False
    escape = False

    for idx in range(start, len(text)):
        ch = text[idx]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : idx + 1]

    return None


def _try_parse_object(candidate: str) -> Optional[dict[str, Any]]:
    """Try parsing a JSON object string, tolerating trailing commas and raw control chars."""
    candidate = candidate.strip()
    if not candidate:
        return None

    for strict in (True, False):
        try:
            parsed = json.loads(candidate, strict=strict)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    cleaned = re.sub(r",\s*([}\]])", r"\1", candidate)
    for strict in (True, False):
        try:
            parsed = json.loads(cleaned, strict=strict)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    return None


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract and parse a JSON object from an LLM response safely."""
    if not raw_text or not raw_text.strip():
        raise ValueError("LLM returned an empty response")

    candidates: list[str] = [raw_text.strip()]

    # Extract fenced code blocks (prefer ```json)
    fenced_json = re.findall(r"```json\s*([\s\S]*?)```", raw_text, flags=re.IGNORECASE)
    fenced_any = re.findall(r"```\s*([\s\S]*?)```", raw_text)
    candidates.extend(fenced_json)
    candidates.extend(fenced_any)

    for candidate in candidates:
        parsed = _try_parse_object(candidate)
        if parsed is not None:
            return parsed

        balanced = _find_balanced_json_object(candidate)
        if balanced is not None:
            parsed = _try_parse_object(balanced)
            if parsed is not None:
                return parsed

    raise ValueError("Could not parse a valid JSON object from the LLM response")


def sanitize_untrusted_text(text: str, tags: tuple[str, ...] = ()) -> str:
    """Neutralize XML-like delimiter closing tags inside untrusted user/file text."""
    if not text:
        return ""
    default_tags = ("user_prompt", "user_goal", "project_context", "knowledge_base")
    all_tags = default_tags + tuple(tags)
    sanitized = text
    for tag in all_tags:
        pattern = re.compile(rf"<\s*/?\s*{re.escape(tag)}\s*>", flags=re.IGNORECASE)
        sanitized = pattern.sub(f"[{tag}]", sanitized)
    return sanitized
