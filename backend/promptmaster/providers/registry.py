"""Provider registry & factory for default, evaluation, and test-execution models."""
from typing import Literal, Optional

from promptmaster.core.config import (
    DEFAULT_BASE_URLS,
    DEFAULT_MODELS,
    ProviderConfig,
    load_toolkit_settings,
)
from promptmaster.providers.base import LLMProvider
from promptmaster.providers.openai_compat import OpenAICompatibleProvider

ProviderPurpose = Literal["default", "eval", "test"]


def get_provider(
    purpose: ProviderPurpose = "default",
    config_override: Optional[ProviderConfig] = None,
    model_override: Optional[str] = None,
) -> LLMProvider:
    """Resolve an LLMProvider for default optimization, evaluation, or test execution."""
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

    if model_override:
        cfg = cfg.model_copy(update={"model": model_override})

    return OpenAICompatibleProvider(cfg)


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
