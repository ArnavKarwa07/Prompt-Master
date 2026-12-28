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


_TEMPLATE_VAR_RE = re.compile(
    r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}|(?<!\{)\{([a-zA-Z_][a-zA-Z0-9_]*)\}(?!\})"
)


def _render_test_prompt(template: str, variables: dict) -> str:
    def _replace(match: re.Match[str]) -> str:
        name = match.group(1) or match.group(2)
        if name in variables:
            val = variables[name]
            return val if isinstance(val, str) else json.dumps(val)
        return match.group(0)

    return _TEMPLATE_VAR_RE.sub(_replace, template)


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

    # Validate request bounds fast before iterating over cases.
    try:
        LLMRequest(
            messages=[ChatMessage(role="user", content="validate")],
            temperature=temperature,
            max_tokens=max_tokens,
        )
    except Exception as exc:
        raise ValueError(f"Invalid test run parameters: {exc}") from exc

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
    observed_providers_models: set[tuple[str, str]] = set()
    failover_sources: list[str] = []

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
            observed_providers_models.add((llm_resp.provider, llm_resp.model))
            latencies.append(llm_resp.latency_ms)

            meta = getattr(llm_resp, "metadata", None) or {}
            if isinstance(meta, dict):
                fb_from = meta.get("fallback_from")
                if fb_from and fb_from not in failover_sources:
                    failover_sources.append(str(fb_from))
                for att in meta.get("failover_attempts") or []:
                    if att and str(att) not in failover_sources:
                        failover_sources.append(str(att))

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
                    provider=llm_resp.provider,
                    model=llm_resp.model,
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
    tokens_partial = bool(has_missing_usage)
    total_tokens = sum(token_totals) if (token_totals and not has_missing_usage) else None

    notes: list[str] = []
    if has_missing_usage:
        notes.append(
            "One or more responses did not include provider token usage; total_tokens is omitted (tokens_partial=True)."
        )
    if failover_sources:
        notes.append(f"Failover occurred during execution from: {', '.join(failover_sources)}.")
    if len(observed_providers_models) > 1:
        pairs = ", ".join(f"{p}/{m}" for p, m in sorted(observed_providers_models))
        notes.append(f"Multiple provider/model pairs responded during this run: {pairs}.")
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
        tokens_partial=tokens_partial,
        results=results,
        notes=notes,
    )
