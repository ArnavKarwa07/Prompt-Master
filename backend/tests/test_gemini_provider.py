"""Protocol-level tests verifying the Google Gemini OpenAI-compatible provider adapter."""
import json
from unittest.mock import patch

import httpx
import pytest

from promptmaster.core.config import ProviderConfig
from promptmaster.providers.base import ChatMessage, LLMRequest, ProviderError
from promptmaster.providers.openai_compat import OpenAICompatibleProvider


def _gemini_cfg(max_retries: int = 1) -> ProviderConfig:
    return ProviderConfig(
        provider="gemini",
        api_key="AIzaSyntheticProtocolTestOnly000000000",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        model="gemini-3.5-flash-lite",
        timeout_seconds=10.0,
        max_retries=max_retries,
    )


def _patch_httpx(handler):
    real_async_client = httpx.AsyncClient

    def _factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_async_client(*args, **kwargs)

    return patch("promptmaster.providers.openai_compat.httpx.AsyncClient", side_effect=_factory)


async def test_gemini_request_contract_and_usage_parsing():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "gemini-3.5-flash-lite",
                "choices": [
                    {
                        "message": {"content": '{"optimized_prompt": "Extract JSON."}'},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 9, "total_tokens": 21},
            },
        )

    provider = OpenAICompatibleProvider(_gemini_cfg())
    with _patch_httpx(handler):
        resp = await provider.generate(
            LLMRequest(
                messages=[
                    ChatMessage(role="system", content="Be precise."),
                    ChatMessage(role="user", content="Improve prompt"),
                ],
                temperature=0.2,
                response_format_json=True,
            )
        )

    assert captured["url"] == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert captured["auth"] == "Bearer AIzaSyntheticProtocolTestOnly000000000"
    assert captured["body"]["model"] == "gemini-3.5-flash-lite"
    assert captured["body"]["response_format"] == {"type": "json_object"}
    assert resp.provider == "gemini"
    assert resp.model == "gemini-3.5-flash-lite"
    assert resp.usage == {"prompt_tokens": 12, "completion_tokens": 9, "total_tokens": 21}


async def test_gemini_list_content_parts_and_format_downgrade():
    seen_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen_payloads.append(body)
        if len(seen_payloads) == 1:
            return httpx.Response(400, json={"error": {"message": "response_format unsupported"}})
        return httpx.Response(
            200,
            json={
                "model": "gemini-3.5-flash-lite",
                "choices": [
                    {
                        "message": {"content": [{"type": "text", "text": "Part 1"}, {"type": "text", "text": "Part 2"}]},
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    provider = OpenAICompatibleProvider(_gemini_cfg(max_retries=0))
    with _patch_httpx(handler):
        resp = await provider.generate(
            LLMRequest(
                messages=[ChatMessage(role="user", content="Hi")],
                response_format_json=True,
            )
        )

    assert len(seen_payloads) == 2
    assert "response_format" in seen_payloads[0]
    assert "response_format" not in seen_payloads[1]
    assert resp.content == "Part 1\nPart 2"
    assert resp.usage is None


async def test_gemini_error_messages_are_human_friendly():
    def auth_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "API_KEY_INVALID"}})

    def rate_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "Quota exceeded"}})

    provider = OpenAICompatibleProvider(_gemini_cfg(max_retries=0))

    with _patch_httpx(auth_handler):
        with pytest.raises(ProviderError) as auth_exc:
            await provider.generate(LLMRequest(messages=[ChatMessage(role="user", content="Hi")]))
    assert auth_exc.value.status_code == 503
    assert "LLM_API_KEY" not in auth_exc.value.message
    assert "api key" in auth_exc.value.message.lower()

    with _patch_httpx(rate_handler):
        with pytest.raises(ProviderError) as rate_exc:
            await provider.generate(LLMRequest(messages=[ChatMessage(role="user", content="Hi")]))
    assert rate_exc.value.status_code == 429
    assert rate_exc.value.code == "rate_limit"
