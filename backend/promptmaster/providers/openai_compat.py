"""
OpenAI-compatible Chat Completions Provider Adapter.

Works with OpenAI, Groq, OpenRouter, Together, Ollama (/v1), vLLM, LiteLLM,
and any other endpoint implementing POST /chat/completions.
"""
import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import logging
import math
import random
import time
from typing import Any, Optional
import weakref

import httpx

from promptmaster.core.config import ProviderConfig
from promptmaster.providers.base import LLMProvider, LLMRequest, LLMResponse, ProviderError

logger = logging.getLogger(__name__)

_ORIGINAL_ASYNC_CLIENT = httpx.AsyncClient
_LOOP_CLIENTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[float, httpx.AsyncClient]] = (
    weakref.WeakKeyDictionary()
)


async def close_shared_clients() -> None:
    """Close any pooled httpx.AsyncClient instances bound to the current event loop."""
    loop = asyncio.get_running_loop()
    pool = _LOOP_CLIENTS.pop(loop, None)
    if not pool:
        return
    for client in pool.values():
        try:
            if not client.is_closed:
                await client.aclose()
        except Exception:
            pass


def _get_pooled_client(timeout_seconds: float) -> httpx.AsyncClient:
    loop = asyncio.get_running_loop()
    pool = _LOOP_CLIENTS.setdefault(loop, {})
    client = pool.get(timeout_seconds)
    if client is None or client.is_closed:
        client = _ORIGINAL_ASYNC_CLIENT(timeout=timeout_seconds)
        pool[timeout_seconds] = client
    return client


def _parse_retry_after(header_value: Optional[str]) -> Optional[float]:
    """Parse an HTTP Retry-After header (seconds or HTTP-date) into non-negative finite seconds."""
    if not header_value:
        return None
    raw = header_value.strip()
    if not raw:
        return None
    try:
        seconds = float(raw)
        if not math.isfinite(seconds):
            return None
        return max(0.0, seconds)
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = (dt - datetime.now(timezone.utc)).total_seconds()
        if not math.isfinite(delta):
            return None
        return max(0.0, delta)
    except (TypeError, ValueError, OverflowError):
        return None


class OpenAICompatibleProvider(LLMProvider):
    """Async HTTP provider for OpenAI-compatible chat/completions endpoints."""

    def __init__(self, config: ProviderConfig):
        self.config = config

    @property
    def provider_name(self) -> str:
        return self.config.provider

    @property
    def model_name(self) -> str:
        return self.config.model or ""

    @property
    def is_configured(self) -> bool:
        return self.config.is_configured

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if not self.is_configured:
            raise ProviderError(
                code="provider_not_configured",
                message=(
                    "AI rewriting is unavailable right now because no model provider is connected. "
                    "Instant checks, templates, and structural comparisons still work."
                ),
                status_code=503,
            )

        model = request.model_override or self.config.model
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"  # type: ignore[union-attr]
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
        }
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if request.response_format_json:
            payload["response_format"] = {"type": "json_object"}

        max_attempts = self.config.max_retries + 1
        attempt = 0
        did_downgrade_format = False
        last_error: ProviderError | None = None

        async def _execute_with_client(client: httpx.AsyncClient) -> LLMResponse:
            nonlocal attempt, did_downgrade_format, last_error, request
            while attempt < max_attempts:
                start = time.perf_counter()
                try:
                    resp = await client.post(url, headers=headers, json=payload)
                except httpx.TimeoutException:
                    last_error = ProviderError(
                        code="timeout",
                        message=f"Provider '{self.provider_name}' timed out after {self.config.timeout_seconds}s.",
                        status_code=504,
                    )
                    if attempt < max_attempts - 1:
                        await asyncio.sleep(0.5 * (2**attempt))
                        attempt += 1
                        continue
                    raise last_error
                except httpx.HTTPError as exc:
                    last_error = ProviderError(
                        code="network_error",
                        message=f"Could not reach provider '{self.provider_name}' ({type(exc).__name__}).",
                        status_code=502,
                    )
                    if attempt < max_attempts - 1:
                        await asyncio.sleep(0.5 * (2**attempt))
                        attempt += 1
                        continue
                    raise last_error

                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

                if resp.status_code == 429:
                    retry_after = _parse_retry_after(resp.headers.get("retry-after"))
                    last_error = ProviderError(
                        code="rate_limit",
                        message=f"Provider '{self.provider_name}' rate-limited the request (HTTP 429).",
                        status_code=429,
                        retry_after_seconds=retry_after,
                    )
                    if attempt < max_attempts - 1:
                        base_delay = (
                            min(10.0, retry_after)
                            if retry_after is not None
                            else min(10.0, 1.0 * (2**attempt))
                        )
                        jitter = random.uniform(0.0, 0.25)
                        await asyncio.sleep(base_delay + jitter)
                        attempt += 1
                        continue
                    raise last_error

                if resp.status_code in (401, 403):
                    raise ProviderError(
                        code="auth_error",
                        message=f"Could not authenticate with {self.provider_name}. Please check the configured API key.",
                        status_code=503,
                    )

                if resp.status_code == 400 and request.response_format_json and not did_downgrade_format:
                    # Decouple response_format downgrade from max_retries so it
                    # still retries once even when LLM_MAX_RETRIES=0.
                    did_downgrade_format = True
                    payload.pop("response_format", None)
                    request = request.model_copy(update={"response_format_json": False})
                    continue

                if resp.status_code >= 500:
                    retry_after = (
                        _parse_retry_after(resp.headers.get("retry-after"))
                        if resp.status_code == 503
                        else None
                    )
                    last_error = ProviderError(
                        code="upstream_error",
                        message=f"Provider '{self.provider_name}' returned HTTP {resp.status_code}.",
                        status_code=502,
                        retry_after_seconds=retry_after,
                    )
                    if attempt < max_attempts - 1:
                        await asyncio.sleep(0.5 * (2**attempt))
                        attempt += 1
                        continue
                    raise last_error

                if resp.status_code >= 400:
                    safe_detail = f"HTTP {resp.status_code}"
                    try:
                        err_body = resp.json()
                        msg = err_body.get("error", {}).get("message") if isinstance(err_body, dict) else None
                        if isinstance(msg, str) and msg:
                            safe_detail = msg[:240]
                    except Exception:
                        pass
                    lower_detail = safe_detail.lower()
                    error_code = (
                        "model_unavailable"
                        if resp.status_code == 404
                        or ("model" in lower_detail and ("not found" in lower_detail or "decommissioned" in lower_detail))
                        else "bad_request"
                    )
                    raise ProviderError(
                        code=error_code,
                        message=f"Provider '{self.provider_name}' rejected the request: {safe_detail}",
                        status_code=502,
                    )

                metadata: dict[str, Any] = {}
                try:
                    data = resp.json()
                    choice = data["choices"][0]
                    raw_content = choice["message"]["content"]
                    finish_reason = choice.get("finish_reason")
                    if raw_content is None and finish_reason == "length":
                        metadata["empty_due_to_length"] = True
                        logger.warning(
                            "Provider '%s' (%s) returned null content with finish_reason='length'.",
                            self.provider_name,
                            model,
                        )
                    if isinstance(raw_content, list):
                        parts: list[str] = []
                        for item in raw_content:
                            if isinstance(item, str):
                                parts.append(item)
                            elif isinstance(item, dict) and "text" in item:
                                parts.append(str(item["text"]))
                        content = "\n".join(parts)
                    elif isinstance(raw_content, str):
                        content = raw_content
                    else:
                        content = str(raw_content or "")
                except Exception as exc:
                    raise ProviderError(
                        code="malformed_response",
                        message="The AI provider returned an unexpected response format. Please try again.",
                        status_code=502,
                    ) from exc

                # Capture usage ONLY if actually returned by the provider (never fabricate)
                usage: dict[str, int] | None = None
                raw_usage = data.get("usage")
                if isinstance(raw_usage, dict):
                    parsed_usage: dict[str, int] = {}
                    for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                        val = raw_usage.get(k)
                        if isinstance(val, int) and not isinstance(val, bool):
                            parsed_usage[k] = val
                    if parsed_usage:
                        usage = parsed_usage

                return LLMResponse(
                    content=content,
                    provider=self.provider_name,
                    model=str(data.get("model") or model),
                    latency_ms=latency_ms,
                    usage=usage,
                    raw_finish_reason=finish_reason,
                    metadata=metadata,
                )

            raise last_error or ProviderError("upstream_error", "LLM request failed", 502)

        # Reuse a per-event-loop pooled client only when httpx.AsyncClient has not been monkeypatched.
        if httpx.AsyncClient is _ORIGINAL_ASYNC_CLIENT:
            client = _get_pooled_client(self.config.timeout_seconds)
            return await _execute_with_client(client)

        async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
            return await _execute_with_client(client)
