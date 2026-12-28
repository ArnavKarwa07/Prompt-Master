"""Abstract LLM provider interface and normalized request/response types."""
from abc import ABC, abstractmethod
from typing import Any, Optional

from pydantic import BaseModel, Field


class ProviderError(Exception):
    """Structured error raised by LLM provider adapters."""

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


class ChatMessage(BaseModel):
    """Normalized chat message."""

    role: str
    content: str


class LLMRequest(BaseModel):
    """Normalized inference request independent of any SDK."""

    messages: list[ChatMessage]
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, gt=0)
    response_format_json: bool = False
    model_override: Optional[str] = None


class LLMResponse(BaseModel):
    """Normalized inference response with real usage/latency only (no fabricated values)."""

    content: str
    provider: str
    model: str
    latency_ms: float
    usage: Optional[dict[str, int]] = None
    raw_finish_reason: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class LLMProvider(ABC):
    """Interface for pluggable LLM inference providers."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Short identifier for this provider (e.g., openai, groq, ollama)."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Default model name used by this provider."""

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Whether minimum credentials/endpoint info are present."""

    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Execute a chat completion and return normalized response + timing/usage."""
