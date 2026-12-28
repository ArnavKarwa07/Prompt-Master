"""Combined prompt evaluation engine (deterministic + optional model-assisted)."""
from typing import Optional

from promptmaster.analysis.linter import lint_prompt
from promptmaster.evaluation.model_assisted import score_with_model
from promptmaster.evaluation.rubrics import get_rubric
from promptmaster.evaluation.structural import score_structurally
from promptmaster.models.schemas import EvaluationResult, RubricDefinition
from promptmaster.providers.base import LLMProvider, ProviderError
from promptmaster.providers.registry import get_provider


async def evaluate_prompt(
    prompt: str,
    objective: Optional[str] = None,
    rubric_id: str = "general",
    custom_rubric: Optional[RubricDefinition] = None,
    use_model: bool = True,
    provider: Optional[LLMProvider] = None,
    model_override: Optional[str] = None,
    declared_variables: Optional[list[str]] = None,
    context_text: Optional[str] = None,
) -> EvaluationResult:
    """Evaluate a prompt returning clearly separated deterministic and model scores."""
    rubric = custom_rubric if custom_rubric is not None else get_rubric(rubric_id)

    lint = lint_prompt(
        prompt=prompt,
        objective=objective,
        task_type=rubric.domain,
        declared_variables=declared_variables,
        context_text=context_text,
    )
    structural_score, structural_criteria = score_structurally(prompt, lint, rubric)

    assumptions = [
        "Structural scores are repeatable deterministic heuristics, not guarantees of task accuracy on a live model.",
    ]
    model_score: Optional[int] = None
    model_criteria = []
    model_summary: Optional[str] = None
    used_provider: Optional[str] = None
    used_model: Optional[str] = None
    failover_from: Optional[str] = None
    latency_ms: Optional[float] = None
    warning: Optional[str] = None

    if use_model:
        active_provider = provider or get_provider(purpose="eval", model_override=model_override)
        if not active_provider.is_configured:
            warning = (
                "Showing structural rubric scores only. Connect a model provider to include AI-assisted feedback."
            )
        else:
            try:
                (
                    model_score,
                    model_criteria,
                    model_summary,
                    used_provider,
                    used_model,
                ) = await score_with_model(
                    prompt=prompt,
                    rubric=rubric,
                    provider=active_provider,
                    objective=objective,
                )
                last_meta = getattr(score_with_model, "last_metadata", None)
                if isinstance(last_meta, dict):
                    failover_from = last_meta.get("failover_from")
                    latency_ms = last_meta.get("latency_ms")
                assumptions.append(
                    "Model-assisted scores are probabilistic LLM judgments and should be validated with real test cases."
                )
            except (ProviderError, ValueError) as exc:
                warning = f"Model-assisted evaluation unavailable ({exc}); deterministic structural evaluation returned."

    return EvaluationResult(
        rubric_id=rubric.id,
        rubric_version=rubric.version,
        structural_score=structural_score,
        model_score=model_score,
        structural_criteria=structural_criteria,
        model_criteria=model_criteria,
        model_summary=model_summary,
        lint_report=lint,
        provider=used_provider,
        model=used_model,
        failover_from=failover_from,
        latency_ms=latency_ms,
        assumptions=assumptions,
        warning=warning,
    )
