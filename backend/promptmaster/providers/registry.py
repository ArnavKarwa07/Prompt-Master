"""Provider registry & factory for default, evaluation, and test-execution models."""
import logging
from typing import Literal, Optional

from promptmaster.core.config import (
    DEFAULT_BASE_URLS,
    DEFAULT_MODELS,
    ProviderConfig,
    load_toolkit_settings,
)
from promptmaster.providers.base import LLMProvider, LLMRequest, LLMResponse, ProviderError
from promptmaster.providers.openai_compat import OpenAICompatibleProvider

logger = logging.getLogger(__name__)

ProviderPurpose = Literal["default", "eval", "test"]

FALLBACK_ERROR_CODES = frozenset(
    {
        "rate_limit",
        "timeout",
        "upstream_error",
        "network_error",
        "auth_error",
        "model_unavailable",
        "provider_not_configured",
    }
)


class FallbackLLMProvider(LLMProvider):
    """Wraps a primary LLMProvider with ordered failover providers.

    Tries ``primary`` first. On retryable/transient failures (429 rate_limit,
    504 timeout, 502/503 upstream_error, network_error) as well as chain-safe
    auth/model errors (auth_error, model_unavailable, provider_not_configured),
    logs a secret-free warning and tries the next configured fallback in order.

    If ``request.model_override`` is explicitly set to a different model than
    the primary default, failover is skipped so an explicit model request is
    never silently served by an unrelated provider.
    """

    def __init__(self, primary: LLMProvider, fallbacks: list[LLMProvider]):
        self.primary = primary
        self.fallbacks = list(fallbacks)

    @property
    def provider_name(self) -> str:
        return self.primary.provider_name

    @property
    def model_name(self) -> str:
        return self.primary.model_name

    @property
    def is_configured(self) -> bool:
        return any(p.is_configured for p in [self.primary, *self.fallbacks])

    async def generate(self, request: LLMRequest) -> LLMResponse:
        # Respect explicit model overrides that differ from the primary's model.
        if request.model_override and request.model_override != self.primary.model_name:
            return await self.primary.generate(request)

        chain = [self.primary, *self.fallbacks]
        configured_indices = [idx for idx, p in enumerate(chain) if p.is_configured]
        if not configured_indices:
            return await self.primary.generate(request)

        failed_from: list[str] = []
        last_error: Optional[ProviderError] = None

        for pos, idx in enumerate(configured_indices):
            provider = chain[idx]
            has_next = pos < len(configured_indices) - 1
            # Do not pass the primary's model name to a different fallback provider.
            attempt_request = (
                request.model_copy(update={"model_override": None})
                if idx > 0 and request.model_override
                else request
            )
            try:
                response = await provider.generate(attempt_request)
                if failed_from:
                    response = response.model_copy(
                        update={
                            "metadata": {
                                **response.metadata,
                                "fallback_from": failed_from[0],
                                "failover_attempts": list(failed_from),
                            }
                        }
                    )
                return response
            except ProviderError as exc:
                last_error = exc
                if not has_next or exc.code not in FALLBACK_ERROR_CODES:
                    raise
                next_provider = chain[configured_indices[pos + 1]]
                failed_from.append(f"{provider.provider_name}/{provider.model_name}")
                logger.warning(
                    "LLM failover: %s/%s failed (%s, status=%s); trying %s/%s",
                    provider.provider_name,
                    provider.model_name,
                    exc.code,
                    exc.status_code,
                    next_provider.provider_name,
                    next_provider.model_name,
                )

        raise last_error or ProviderError("upstream_error", "LLM request failed", 502)


def get_provider(
    purpose: ProviderPurpose = "default",
    config_override: Optional[ProviderConfig] = None,
    model_override: Optional[str] = None,
    fallback_configs: Optional[list[ProviderConfig]] = None,
) -> LLMProvider:
    """Resolve an LLMProvider for default optimization, evaluation, or test execution."""
    settings = None
    if config_override is not None:
        cfg = config_override
    else:
        settings = load_toolkit_settings()
        if purpose == "eval":
            cfg = settings.eval_llm
        elif purpose == "test":
            cfg = settings.test_llm
        else:
            cfg = settings.llm

    explicit_model_differs = bool(model_override and model_override != cfg.model)
    if model_override:
        cfg = cfg.model_copy(update={"model": model_override})

    primary = OpenAICompatibleProvider(cfg)

    resolved_fallbacks: list[ProviderConfig] = []
    if fallback_configs is not None:
        resolved_fallbacks = fallback_configs
    elif purpose == "default" and config_override is None and settings is not None:
        resolved_fallbacks = settings.fallback_llms

    if resolved_fallbacks and not explicit_model_differs:
        seen = {(cfg.provider, cfg.base_url, cfg.model)} if cfg.is_configured else set()
        fb_providers: list[LLMProvider] = []
        for fb in resolved_fallbacks:
            if not fb.is_configured:
                continue
            identity = (fb.provider, fb.base_url, fb.model)
            if identity in seen:
                continue
            seen.add(identity)
            fb_providers.append(OpenAICompatibleProvider(fb))
        if fb_providers:
            return FallbackLLMProvider(primary=primary, fallbacks=fb_providers)

    return primary


def list_supported_providers() -> list[dict[str, str]]:
    """Return metadata about built-in OpenAI-compatible provider presets."""
    order = (
        "gemini",
        "openrouter",
        "groq",
        "cerebras",
        "mistral",
        "nvidia",
        "ollama",
        "openai",
        "together",
        "openai_compatible",
    )
    return [
        {
            "provider": name,
            "default_base_url": DEFAULT_BASE_URLS[name],
            "default_model": DEFAULT_MODELS[name],
        }
        for name in order
    ]
