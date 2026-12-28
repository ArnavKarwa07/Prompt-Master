"""
Prompt Comparison Engine.

Compares two or more prompt candidates using the same objective, rubric, and
(optionally) identical test cases + model config. Never claims execution
superiority when only structural evaluation was performed.
"""
from typing import Optional

from promptmaster.evaluation.engine import evaluate_prompt
from promptmaster.evaluation.rubrics import get_rubric
from promptmaster.experiments.runner import run_prompt_tests
from promptmaster.models.schemas import (
    CandidateComparisonEntry,
    ComparisonReport,
    PromptCandidate,
    RubricDefinition,
    TestCase,
    TestRunReport,
)
from promptmaster.providers.base import LLMProvider


async def compare_prompts(
    candidates: list[PromptCandidate],
    objective: str,
    rubric_id: str = "general",
    custom_rubric: Optional[RubricDefinition] = None,
    use_model_eval: bool = False,
    test_cases: Optional[list[TestCase]] = None,
    eval_provider: Optional[LLMProvider] = None,
    test_provider: Optional[LLMProvider] = None,
    temperature: float = 0.0,
    max_tokens: Optional[int] = None,
) -> ComparisonReport:
    """Compare two or more prompt candidates structurally and optionally via live tests."""
    if len(candidates) < 2:
        raise ValueError("Provide at least two prompt candidates to compare")

    seen_labels: set[str] = set()
    for c in candidates:
        if c.label in seen_labels:
            raise ValueError(f"Duplicate candidate label: '{c.label}'")
        seen_labels.add(c.label)

    rubric = custom_rubric if custom_rubric is not None else get_rubric(rubric_id)
    entries: list[CandidateComparisonEntry] = []
    test_runs: list[TestRunReport] = []
    limitations: list[str] = []
    observed_pairs: set[tuple[str, str]] = set()

    run_execution = bool(test_cases)

    for candidate in candidates:
        ev = await evaluate_prompt(
            prompt=candidate.prompt,
            objective=objective,
            rubric_id=rubric.id,
            custom_rubric=rubric,
            use_model=use_model_eval,
            provider=eval_provider,
        )
        if ev.warning:
            limitations.append(f"[{candidate.label}] {ev.warning}")

        criteria_for_summary = (
            ev.model_criteria if (use_model_eval and ev.model_criteria) else ev.structural_criteria
        )
        strengths = [
            f"{c.criterion} ({c.score}/{c.max_score})"
            for c in sorted(criteria_for_summary, key=lambda x: x.score / x.max_score, reverse=True)[:2]
            if (c.score / c.max_score) >= 0.75
        ]
        weaknesses = [
            f"{c.criterion} ({c.score}/{c.max_score}): {c.evidence}"
            for c in sorted(criteria_for_summary, key=lambda x: x.score / x.max_score)[:2]
            if (c.score / c.max_score) < 0.75
        ]

        pass_rate: Optional[float] = None
        avg_latency: Optional[float] = None
        total_tokens: Optional[int] = None

        if run_execution and test_cases:
            run_report = await run_prompt_tests(
                prompt=candidate.prompt,
                test_cases=test_cases,
                prompt_label=candidate.label,
                temperature=temperature,
                max_tokens=max_tokens,
                provider=test_provider,
            )
            test_runs.append(run_report)
            pass_rate = run_report.pass_rate
            avg_latency = run_report.avg_latency_ms
            total_tokens = run_report.total_tokens
            for res in run_report.results:
                if res.provider and res.model:
                    observed_pairs.add((res.provider, res.model))
            if not any(res.provider and res.model for res in run_report.results):
                observed_pairs.add((run_report.provider, run_report.model))

        entries.append(
            CandidateComparisonEntry(
                label=candidate.label,
                structural_score=ev.structural_score,
                model_score=ev.model_score,
                issue_count=ev.lint_report.issue_count,
                recommendation_count=ev.lint_report.recommendation_count,
                estimated_tokens=ev.lint_report.estimated_tokens,
                pass_rate=pass_rate,
                avg_latency_ms=avg_latency,
                total_tokens=total_tokens,
                strengths=strengths,
                weaknesses=weaknesses,
            )
        )

    if len(observed_pairs) > 1:
        pair_list = ", ".join(f"{p}/{m}" for p, m in sorted(observed_pairs))
        limitations.append(
            f"Heterogeneous models executed across candidates ({pair_list}); compare pass rates and latencies cautiously."
        )

    if run_execution:
        ranked = sorted(
            entries,
            key=lambda e: (
                e.pass_rate if e.pass_rate is not None else -1.0,
                e.model_score if e.model_score is not None else -1,
                e.structural_score,
                -(e.issue_count),
            ),
            reverse=True,
        )
        winner = ranked[0]
        recommendation_reason = (
            f"Recommended '{winner.label}' based on live test execution pass rate "
            f"({(winner.pass_rate or 0.0) * 100:.1f}%) and structural score ({winner.structural_score}/100)."
        )
        mode = "structural_and_execution"
    else:
        ranked = sorted(
            entries,
            key=lambda e: (
                e.structural_score,
                e.model_score if e.model_score is not None else -1,
                -e.issue_count,
                -e.estimated_tokens,
            ),
            reverse=True,
        )
        winner = ranked[0]
        recommendation_reason = (
            f"Structurally, '{winner.label}' scored highest ({winner.structural_score}/100 with "
            f"{winner.issue_count} definite issue(s)). No live test cases were executed, so this "
            "comparison does NOT establish runtime output superiority."
        )
        limitations.append(
            "Structural comparison only: run compare_prompts with test_cases and a configured model provider to measure actual output performance."
        )
        mode = "structural"

    return ComparisonReport(
        objective=objective,
        rubric_id=rubric.id,
        rubric_version=rubric.version,
        comparison_mode=mode,
        candidates=entries,
        recommended_label=winner.label,
        recommendation_reason=recommendation_reason,
        test_runs=test_runs,
        limitations=list(dict.fromkeys(limitations)),
    )
