"""
Embedding Service
Generates vector embeddings via any OpenAI-compatible /embeddings endpoint.
Configured purely through environment variables; gracefully disables itself
when no embedding API key is configured.
"""
import logging
from typing import Optional

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class EmbeddingError(Exception):
    """Raised when embedding generation fails or returns invalid data."""


class EmbeddingService:
    """Async client for OpenAI-compatible embedding generation."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        dimension: Optional[int] = None,
        timeout: Optional[float] = None,
    ):
        self.settings = get_settings()
        self._explicit_api_key = api_key is not None
        self.api_key = api_key if api_key is not None else self.settings.resolved_embedding_api_key
        self.base_url = (base_url or self.settings.resolved_embedding_base_url).rstrip("/")
        self.model = model or self.settings.resolved_embedding_model
        self.dimension = dimension or self.settings.embedding_dimension
        self.timeout = timeout or self.settings.embedding_timeout_seconds

    @property
    def is_available(self) -> bool:
        """True when an embedding provider is enabled and an API key is present."""
        if not self._explicit_api_key and self.settings.embedding_provider == "none":
            return False
        return bool(self.api_key)

    async def embed_texts(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Generate normalized embedding vectors for a list of texts."""
        if not texts:
            return []
        if not self.is_available:
            raise EmbeddingError(
                "Semantic embedding search is unavailable on this server."
            )

        url = f"{self.base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        all_embeddings: list[list[float]] = []

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for start in range(0, len(texts), batch_size):
                batch = [t.strip() or " " for t in texts[start : start + batch_size]]
                payload: dict = {
                    "model": self.model,
                    "input": batch,
                }
                # Pass dimensions parameter for OpenAI v3 and Gemini MRL embedding models
                if self.model.startswith("text-embedding-3") or self.model.startswith("gemini-embedding"):
                    payload["dimensions"] = self.dimension

                try:
                    response = await client.post(url, headers=headers, json=payload)
                except httpx.TimeoutException as e:
                    raise EmbeddingError("Embedding request timed out") from e
                except httpx.HTTPError as e:
                    raise EmbeddingError(f"Embedding request failed: {type(e).__name__}") from e

                if response.status_code == 401:
                    raise EmbeddingError("Embedding provider authentication failed (401)")
                if response.status_code == 429:
                    raise EmbeddingError("Embedding provider rate limit reached (429)")
                if response.status_code >= 400:
                    raise EmbeddingError(
                        f"Embedding provider returned HTTP {response.status_code}"
                    )

                try:
                    body = response.json()
                    data = sorted(body["data"], key=lambda item: item.get("index", 0))
                    vectors = [item["embedding"] for item in data]
                except Exception as e:
                    raise EmbeddingError("Embedding provider returned malformed JSON") from e

                if len(vectors) != len(batch):
                    raise EmbeddingError(
                        f"Embedding count mismatch: expected {len(batch)}, got {len(vectors)}"
                    )

                for vec in vectors:
                    if not isinstance(vec, list) or len(vec) != self.dimension:
                        got_dim = len(vec) if isinstance(vec, list) else -1
                        raise EmbeddingError(
                            f"Embedding dimension mismatch: expected {self.dimension}, got {got_dim}. "
                            "Check EMBEDDING_DIMENSION and database vector column size."
                        )

                all_embeddings.extend(vectors)

        return all_embeddings

    async def embed_query(self, text: str) -> list[float]:
        """Generate an embedding vector for a single search query."""
        vectors = await self.embed_texts([text])
        return vectors[0]


def get_embedding_service() -> EmbeddingService:
    """Factory for EmbeddingService."""
    return EmbeddingService()
