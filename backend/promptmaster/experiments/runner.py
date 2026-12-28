"""
Repeatable Prompt Test Runner.

Executes a prompt candidate against structured TestCases using a configured
LLM provider. Records ONLY real measured latency, provider-reported token
usage (or None if omitted), deterministic assertion outcomes, and errors.
Never fabricates usage or pricing data.
"""
import json
import re
from typing import Optional

from promptmaster.core.text_utils import extract_json_object
from promptmaster.models.schemas import TestCase, TestCaseResult, TestRunReport
from promptmaster.providers.base import ChatMessage, LLMProvider, LLMRequest, ProviderError
from promptmaster.providers.registry import get_provider


def _render_test_prompt(template: str, variables: dict) -> str:
    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in variables:
            val = variables[name]
            return val if isinstance(val, str) else json.dumps(val)
        return match.group(0)

    rendered = re.sub(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}", _replace, template)
    rendered = re.sub(r"(?<!\{)\{([a-zA-Z_][a-zA-Z0-9_]*)\}(?!\})", _replace, rendered)
    return rendered


def _evaluate_assertions(output: str, case: TestCase) -> tuple[bool, list[str]]:
    failed: list[str] = []
    lower_out = output.lower()

    for needle in case.expected_contains:
        if needle.lower() not in lower_out:
            failed.append(f"Missing expected substring: '{needle}'")

    for forbidden in case.expected_not_contains:
        if forbidden.lower() in lower_out:
            failed.append(f"Found forbidden substring: '{forbidden}'")

    if case.expected_json:
        try:
            extract_json_object(output)
        except ValueError:
            failed.append("Output is not a valid JSON object")

    return len(failed) == 0, failed


async def run_prompt_tests(
    prompt: str,
    test_cases: list[TestCase],
    prompt_label: str = "candidate",
    system_prompt: Optional[str] = None,
    temperature: float = 0.0,
    max_tokens: Optional[int] = None,
    provider: Optional[LLMProvider] = None,
    model_override: Optional[str] = None,
) -> TestRunReport:
    """Execute a prompt against a list of test cases and collect real metrics."""
    if not test_cases:
        raise ValueError("At least one test case is required")

    active_provider = provider or get_provider(purpose="test", model_override=model_override)
    if not active_provider.is_configured:
        raise ProviderError(
            code="provider_not_configured",
            message=(
                "Live test runs are unavailable right now because no model provider is connected."
            ),
            status_code=503,
        )

    results: list[TestCaseResult] = []
    latencies: list[float] = []
    token_totals: list[int] = []
    has_missing_usage = False
    passed = 0
    errors = 0
    observed_model = active_provider.model_name

    for case in test_cases:
        rendered = _render_test_prompt(prompt, case.input_variables)
        messages: list[ChatMessage] = []
        if system_prompt:
            messages.append(ChatMessage(role="system", content=system_prompt))
        if case.user_input is not None:
            messages.append(ChatMessage(role="system", content=rendered))
            messages.append(ChatMessage(role="user", content=case.user_input))
        else:
            messages.append(ChatMessage(role="user", content=rendered))

        try:
            llm_resp = await active_provider.generate(
                LLMRequest(
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            )
            observed_model = llm_resp.model
            latencies.append(llm_resp.latency_ms)

            if llm_resp.usage and "total_tokens" in llm_resp.usage:
                token_totals.append(llm_resp.usage["total_tokens"])
            else:
                has_missing_usage = True

            ok, failed_checks = _evaluate_assertions(llm_resp.content, case)
            if ok:
                passed += 1

            results.append(
                TestCaseResult(
                    test_case_id=case.id,
                    prompt_label=prompt_label,
                    rendered_prompt=rendered,
                    output=llm_resp.content,
                    latency_ms=llm_resp.latency_ms,
                    usage=llm_resp.usage,
                    checks_passed=ok,
                    failed_checks=failed_checks,
                )
            )
        except Exception as exc:
            errors += 1
            msg = exc.message if isinstance(exc, ProviderError) else str(exc)[:300]
            results.append(
                TestCaseResult(
                    test_case_id=case.id,
                    prompt_label=prompt_label,
                    rendered_prompt=rendered,
                    checks_passed=False,
                    failed_checks=[],
                    error=msg,
                )
            )

    total = len(test_cases)
    failed = total - passed - errors
    pass_rate = round(passed / total, 4) if total else 0.0
    avg_latency = round(sum(latencies) / len(latencies), 2) if latencies else None
    total_tokens = sum(token_totals) if (token_totals and not has_missing_usage) else (
        sum(token_totals) if token_totals else None
    )

    notes: list[str] = []
    if has_missing_usage:
        notes.append("One or more responses did not include provider token usage; totals may be partial or unavailable.")
    notes.append("No pricing estimates are calculated because provider tariffs change independently.")

    return TestRunReport(
        provider=active_provider.provider_name,
        model=observed_model,
        temperature=temperature,
        max_tokens=max_tokens,
        total_cases=total,
        passed_cases=passed,
        failed_cases=failed,
        error_cases=errors,
        pass_rate=pass_rate,
        avg_latency_ms=avg_latency,
        total_tokens=total_tokens,
        results=results,
        notes=notes,
    )
