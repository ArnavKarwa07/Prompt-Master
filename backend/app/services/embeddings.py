"""
Embedding Service
Generates vector embeddings via any OpenAI-compatible /embeddings endpoint.
Configured purely through environment variables; gracefully disables itself
when no embedding API key is configured.
"""
import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
from typing import Optional
import weakref

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_ORIGINAL_ASYNC_CLIENT = httpx.AsyncClient
_LOOP_CLIENTS: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient]" = (
    weakref.WeakKeyDictionary()
)
_DEFAULT_MAX_RETRIES = 2


def _parse_retry_after(header_value: Optional[str]) -> Optional[float]:
    """Parse HTTP Retry-After header (seconds or HTTP-date) into non-negative seconds."""
    if not header_value:
        return None
    raw = header_value.strip()
    if not raw:
        return None
    try:
        return max(0.0, float(raw))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


async def close_shared_clients() -> None:
    """Close all pooled httpx.AsyncClient instances managed by EmbeddingService."""
    clients = list(_LOOP_CLIENTS.values())
    _LOOP_CLIENTS.clear()
    for client in clients:
        try:
            if not client.is_closed:
                await client.aclose()
        except Exception as exc:
            logger.debug("Ignoring error closing embedding HTTP client (%s)", type(exc).__name__)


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
        max_retries: int = _DEFAULT_MAX_RETRIES,
    ):
        self.settings = get_settings()
        self._explicit_api_key = api_key is not None
        self.api_key = api_key if api_key is not None else self.settings.resolved_embedding_api_key
        self.base_url = (base_url or self.settings.resolved_embedding_base_url).rstrip("/")
        self.model = model or self.settings.resolved_embedding_model
        self.dimension = dimension or self.settings.embedding_dimension
        self.timeout = timeout or self.settings.embedding_timeout_seconds
        self.max_retries = max(0, max_retries)

    @staticmethod
    async def close_shared_clients() -> None:
        """Close all pooled embedding HTTP clients."""
        await close_shared_clients()

    @property
    def is_available(self) -> bool:
        """True when an embedding provider is enabled and an API key is present."""
        if not self._explicit_api_key and self.settings.embedding_provider == "none":
            return False
        return bool(self.api_key)

    def _get_shared_client(self) -> httpx.AsyncClient:
        loop = asyncio.get_running_loop()
        client = _LOOP_CLIENTS.get(loop)
        if client is None or client.is_closed:
            client = _ORIGINAL_ASYNC_CLIENT(timeout=self.timeout)
            _LOOP_CLIENTS[loop] = client
        return client

    async def _post_with_retry(
        self,
        client: httpx.AsyncClient,
        url: str,
        headers: dict[str, str],
        payload: dict,
    ) -> httpx.Response:
        max_attempts = self.max_retries + 1
        last_error: Optional[EmbeddingError] = None

        for attempt in range(max_attempts):
            try:
                response = await client.post(url, headers=headers, json=payload, timeout=self.timeout)
            except httpx.TimeoutException as e:
                last_error = EmbeddingError("Embedding request timed out")
                if attempt < max_attempts - 1:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise last_error from e
            except httpx.HTTPError as e:
                raise EmbeddingError(f"Embedding request failed: {type(e).__name__}") from e

            if response.status_code == 429:
                retry_after = _parse_retry_after(response.headers.get("retry-after"))
                last_error = EmbeddingError("Embedding provider rate limit reached (429)")
                if attempt < max_attempts - 1:
                    delay = (
                        retry_after
                        if (retry_after is not None and retry_after <= 5.0)
                        else min(5.0, 0.5 * (2**attempt))
                    )
                    await asyncio.sleep(delay)
                    continue
                raise last_error

            if response.status_code >= 500:
                retry_after = _parse_retry_after(response.headers.get("retry-after"))
                last_error = EmbeddingError(
                    f"Embedding provider returned HTTP {response.status_code}"
                )
                if attempt < max_attempts - 1:
                    delay = (
                        retry_after
                        if (retry_after is not None and retry_after <= 5.0)
                        else min(5.0, 0.5 * (2**attempt))
                    )
                    await asyncio.sleep(delay)
                    continue
                raise last_error

            if response.status_code == 401:
                raise EmbeddingError("Embedding provider authentication failed (401)")
            if response.status_code >= 400:
                raise EmbeddingError(
                    f"Embedding provider returned HTTP {response.status_code}"
                )

            return response

        raise last_error or EmbeddingError("Embedding request failed")

    async def _embed_batches(
        self,
        client: httpx.AsyncClient,
        texts: list[str],
        batch_size: int,
    ) -> list[list[float]]:
        url = f"{self.base_url}/embeddings"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        all_embeddings: list[list[float]] = []

        for start in range(0, len(texts), batch_size):
            batch = [t.strip() or " " for t in texts[start : start + batch_size]]
            payload: dict = {
                "model": self.model,
                "input": batch,
            }
            # Pass dimensions parameter for OpenAI v3 and Gemini MRL embedding models
            if self.model.startswith("text-embedding-3") or self.model.startswith("gemini-embedding"):
                payload["dimensions"] = self.dimension

            response = await self._post_with_retry(client, url, headers, payload)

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

    async def embed_texts(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Generate normalized embedding vectors for a list of texts."""
        if not texts:
            return []
        if not self.is_available:
            raise EmbeddingError(
                "Semantic embedding search is unavailable on this server."
            )

        # Reuse pooled client only when httpx.AsyncClient has not been monkeypatched.
        if httpx.AsyncClient is _ORIGINAL_ASYNC_CLIENT:
            client = self._get_shared_client()
            return await self._embed_batches(client, texts, batch_size)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            return await self._embed_batches(client, texts, batch_size)

    async def embed_query(self, text: str) -> list[float]:
        """Generate an embedding vector for a single search query."""
        vectors = await self.embed_texts([text])
        return vectors[0]


def get_embedding_service() -> EmbeddingService:
    """Factory for EmbeddingService."""
    return EmbeddingService()
