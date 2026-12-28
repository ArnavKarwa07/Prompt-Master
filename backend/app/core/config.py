"""
Application Configuration Module
Centralizes all environment variables and settings for the Prompt Master backend.
"""
from functools import lru_cache
import os
from typing import Literal, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from promptmaster.core.config import (
    ProviderConfig,
    ToolkitSettings,
    load_toolkit_settings,
    resolve_provider_config,
)


_DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000,"
    "http://127.0.0.1:3000,"
    "https://prompt-master-sepia.vercel.app"
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    All external service keys are optional so the server can start and serve
    health checks and agent metadata; individual services validate required
    keys at runtime.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False,
        extra="ignore",
    )

    # ---- Unified OpenAI-Compatible LLM Provider ----
    llm_provider: Optional[str] = None
    llm_api_key: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_model: Optional[str] = None
    llm_fallback_providers: Optional[str] = None
    eval_llm_provider: Optional[str] = None
    eval_llm_api_key: Optional[str] = None
    eval_llm_base_url: Optional[str] = None
    eval_llm_model: Optional[str] = None
    test_llm_provider: Optional[str] = None
    test_llm_api_key: Optional[str] = None
    test_llm_base_url: Optional[str] = None
    test_llm_model: Optional[str] = None
    gemini_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    cerebras_api_key: Optional[str] = None
    mistral_api_key: Optional[str] = None
    nvidia_api_key: Optional[str] = None

    # ---- LLM (Groq legacy fallback) ----
    groq_api_key: Optional[str] = None
    # Note: Groq retired Llama 3.1/3.3 from its free/developer tier in Aug 2026.
    primary_model: str = "openai/gpt-oss-120b"
    secondary_model: str = "openai/gpt-oss-20b"
    llm_timeout_seconds: float = Field(default=45.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)

    # ---- Supabase (service role used server-side) ----
    supabase_url: Optional[str] = None
    supabase_anon_key: Optional[str] = None
    supabase_service_key: Optional[str] = None
    storage_bucket: str = "user-files"

    # ---- Clerk Auth ----
    clerk_secret_key: Optional[str] = None
    clerk_publishable_key: Optional[str] = None
    clerk_jwks_url: Optional[str] = None
    clerk_issuer: Optional[str] = None
    clerk_authorized_parties: Optional[str] = None

    # ---- Embeddings & RAG ----
    embedding_provider: Literal["auto", "openai", "gemini", "none"] = "auto"
    embedding_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    embedding_base_url: str = "https://api.openai.com/v1"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimension: int = Field(default=1536, gt=0)
    embedding_timeout_seconds: float = Field(default=20.0, gt=0)

    # ---- Chunking & Context Budgets ----
    max_chunk_size: int = Field(default=500, gt=50)
    chunk_overlap: int = Field(default=50, ge=0)
    max_chunks_per_file: int = Field(default=50, gt=0, le=200)
    max_upload_size_mb: int = Field(default=5, gt=0, le=25)
    max_kb_context_tokens: int = Field(default=1200, gt=100)
    max_project_context_tokens: int = Field(default=1500, gt=100)
    rag_match_threshold: float = Field(default=0.3, ge=0.0, le=1.0)
    rag_match_count: int = Field(default=6, gt=0, le=20)

    # ---- History & Rate Limiting ----
    max_history_per_user: int = Field(default=10, gt=0, le=100)
    rate_limit_enabled: bool = True
    rate_limit_optimize: str = "20/minute"
    rate_limit_analyze: str = "30/minute"
    rate_limit_toolkit_read: str = "60/minute"

    # ---- Server & CORS ----
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    cors_origins: str = _DEFAULT_CORS_ORIGINS

    @property
    def cors_origins_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        explicitly_set = "cors_origins" in self.model_fields_set or bool(
            (os.getenv("CORS_ORIGINS") or "").strip()
        )
        if not self.debug and not explicitly_set:
            origins = [
                o for o in origins
                if "localhost" not in o.lower() and "127.0.0.1" not in o
            ]
        return origins

    @property
    def clerk_authorized_parties_list(self) -> list[str]:
        if not self.clerk_authorized_parties:
            return []
        return [p.strip() for p in self.clerk_authorized_parties.split(",") if p.strip()]

    @property
    def _resolved_explicit_embedding_key(self) -> Optional[str]:
        key = self.embedding_api_key or self.openai_api_key
        if not key or key.strip() in ("", "your_openai_api_key_here", "your_embedding_api_key_here"):
            return None
        return key.strip()

    @property
    def _resolved_gemini_key(self) -> Optional[str]:
        # Real process environment variables must always take precedence over .env values.
        key = os.getenv("GEMINI_API_KEY") or self.gemini_api_key
        if not key or key.strip() in ("", "your_gemini_api_key_here"):
            return None
        return key.strip()

    @property
    def resolved_embedding_provider(self) -> Literal["openai", "gemini", "none"]:
        if self.embedding_provider == "none":
            return "none"
        if self.embedding_provider == "openai":
            return "openai"
        if self.embedding_provider == "gemini":
            return "gemini"
        # "auto": prefer explicit OpenAI/embedding key; fall back to free Gemini embeddings.
        if self._resolved_explicit_embedding_key is not None:
            return "openai"
        if self._resolved_gemini_key is not None:
            return "gemini"
        return "none"

    @property
    def resolved_embedding_api_key(self) -> Optional[str]:
        provider = self.resolved_embedding_provider
        if provider == "gemini":
            return self._resolved_gemini_key
        if provider == "openai":
            return self._resolved_explicit_embedding_key
        return None

    @property
    def resolved_embedding_base_url(self) -> str:
        if (
            self.resolved_embedding_provider == "gemini"
            and self.embedding_base_url.rstrip("/") == "https://api.openai.com/v1"
        ):
            return "https://generativelanguage.googleapis.com/v1beta/openai"
        return self.embedding_base_url.rstrip("/")

    @property
    def resolved_embedding_model(self) -> str:
        if (
            self.resolved_embedding_provider == "gemini"
            and self.embedding_model == "text-embedding-3-small"
        ):
            return "gemini-embedding-001"
        return self.embedding_model

    @property
    def is_embedding_configured(self) -> bool:
        if self.embedding_provider == "none":
            return False
        return self.resolved_embedding_api_key is not None

    def build_toolkit_env(self) -> dict[str, Optional[str]]:
        """Build an env mapping merging Settings (.env) with process os.environ.

        Real process environment variables (including pytest monkeypatch.setenv)
        always take precedence over ``.env`` values on Settings.
        """
        env: dict[str, Optional[str]] = dict(os.environ)
        defaults: dict[str, Optional[str]] = {
            "LLM_PROVIDER": self.llm_provider,
            "LLM_API_KEY": self.llm_api_key,
            "LLM_BASE_URL": self.llm_base_url,
            "LLM_MODEL": self.llm_model,
            "LLM_FALLBACK_PROVIDERS": self.llm_fallback_providers,
            "EVAL_LLM_PROVIDER": self.eval_llm_provider,
            "EVAL_LLM_API_KEY": self.eval_llm_api_key,
            "EVAL_LLM_BASE_URL": self.eval_llm_base_url,
            "EVAL_LLM_MODEL": self.eval_llm_model,
            "TEST_LLM_PROVIDER": self.test_llm_provider,
            "TEST_LLM_API_KEY": self.test_llm_api_key,
            "TEST_LLM_BASE_URL": self.test_llm_base_url,
            "TEST_LLM_MODEL": self.test_llm_model,
            "GEMINI_API_KEY": self.gemini_api_key,
            "OPENROUTER_API_KEY": self.openrouter_api_key,
            "GROQ_API_KEY": self.groq_api_key,
            "CEREBRAS_API_KEY": self.cerebras_api_key,
            "MISTRAL_API_KEY": self.mistral_api_key,
            "NVIDIA_API_KEY": self.nvidia_api_key,
            "OPENAI_API_KEY": self.openai_api_key,
            "PRIMARY_MODEL": self.primary_model,
            "LLM_TIMEOUT_SECONDS": str(self.llm_timeout_seconds),
            "LLM_MAX_RETRIES": str(self.llm_max_retries),
        }
        for key, value in defaults.items():
            if value is not None and key not in env:
                env[key] = value
        return env

    def resolve_toolkit_settings(self) -> ToolkitSettings:
        """Resolve full ToolkitSettings honoring both ``.env`` and ``os.environ``."""
        return load_toolkit_settings(env=self.build_toolkit_env())

    def resolve_llm_config(self) -> ProviderConfig:
        """Resolve the active LLM provider config from Settings and environment.

        Delegates to ``promptmaster.core.config.resolve_provider_config`` so the
        legacy ``/api/v1/prompts/optimize`` route honors the same free-tier
        providers (Gemini, OpenRouter, Groq, Cerebras, Mistral, NVIDIA, Ollama)
        as the toolkit, CLI, and MCP server — including values loaded from ``.env``.
        """
        return resolve_provider_config("LLM", env=self.build_toolkit_env())

    @property
    def is_llm_configured(self) -> bool:
        ts = self.resolve_toolkit_settings()
        return ts.llm.is_configured or any(fb.is_configured for fb in ts.fallback_llms)

    @property
    def is_supabase_configured(self) -> bool:
        if not self.supabase_url or not self.supabase_service_key:
            return False
        return (
            self.supabase_url.strip() not in ("", "https://your-project.supabase.co")
            and self.supabase_service_key.strip() not in ("", "your_service_key_here")
        )

    @property
    def is_clerk_configured(self) -> bool:
        if not self.clerk_jwks_url:
            return False
        return self.clerk_jwks_url.strip() not in (
            "",
            "https://your-clerk-domain.clerk.accounts.dev/.well-known/jwks.json",
        )


@lru_cache()
def get_settings() -> Settings:
    """Cached settings instance."""
    return Settings()
