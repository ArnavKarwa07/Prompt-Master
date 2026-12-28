"""
Deterministic Structured Prompt Constructor.

Builds a clean, predictable prompt from structured requirements WITHOUT
requiring an LLM. Optionally accepts LLM refinement when explicitly requested.
"""
from typing import Optional

from promptmaster.analysis.linter import lint_prompt
from promptmaster.core.text_utils import estimate_tokens
from promptmaster.models.schemas import BuildPromptResult, PromptRequirements


def _wrap(title: str, tag: str, body: str, style: str) -> str:
    body = body.strip()
    if style == "xml":
        return f"<{tag}>\n{body}\n</{tag}>"
    return f"## {title}\n{body}"


def build_prompt(
    requirements: PromptRequirements,
    refine_with_llm: bool = False,
) -> BuildPromptResult:
    """Construct a structured prompt deterministically from requirements.

    Note: for async LLM refinement, use `build_prompt_async()`.
    """
    if refine_with_llm:
        raise ValueError("Use build_prompt_async() when refine_with_llm=True.")

    style = requirements.delimiter_style
    parts: list[str] = []
    sections: list[str] = []

    if requirements.role:
        parts.append(_wrap("Role", "role", requirements.role, style))
        sections.append("role")

    obj_lines = [requirements.objective.strip()]
    if requirements.target_environment:
        obj_lines.append(f"Target environment/model: {requirements.target_environment.strip()}")
    parts.append(_wrap("Objective", "objective", "\n".join(obj_lines), style))
    sections.append("objective")

    if requirements.task_description:
        parts.append(_wrap("Task", "task", requirements.task_description, style))
        sections.append("task")

    context_lines: list[str] = []
    if requirements.background:
        context_lines.append(requirements.background.strip())
    if requirements.audience:
        context_lines.append(f"Target audience: {requirements.audience.strip()}")
    if context_lines:
        parts.append(_wrap("Context", "context", "\n\n".join(context_lines), style))
        sections.append("context")

    if requirements.input_variables:
        var_lines = [
            f"- `{var}`: {{{{{var}}}}}" if requirements.include_placeholders else f"- `{var}`"
            for var in requirements.input_variables
        ]
        if style == "xml":
            body = "\n".join(
                f"  <{var}>{{{{{var}}}}}</{var}>" if requirements.include_placeholders else f"  <{var} />"
                for var in requirements.input_variables
            )
            parts.append(f"<inputs>\n{body}\n</inputs>")
        else:
            parts.append(_wrap("Inputs", "inputs", "\n".join(var_lines), style))
        sections.append("inputs")

    if requirements.tools:
        tool_blocks: list[str] = []
        for tool in requirements.tools:
            lines = [f"- **{tool.name}**: {tool.description}"]
            if tool.parameters:
                lines.append(f"  - Parameters: {tool.parameters}")
            if tool.when_to_use:
                lines.append(f"  - When to use: {tool.when_to_use}")
            if tool.failure_behavior:
                lines.append(f"  - On failure: {tool.failure_behavior}")
            tool_blocks.append("\n".join(lines))
        parts.append(_wrap("Available Tools", "tools", "\n".join(tool_blocks), style))
        sections.append("tools")

    if requirements.constraints:
        c_body = "\n".join(f"- {c.strip()}" for c in requirements.constraints if c.strip())
        if c_body:
            parts.append(_wrap("Constraints", "constraints", c_body, style))
            sections.append("constraints")

    if requirements.output_format:
        parts.append(_wrap("Output Format", "output_format", requirements.output_format, style))
        sections.append("output_format")

    if requirements.examples:
        ex_blocks: list[str] = []
        for idx, ex in enumerate(requirements.examples, start=1):
            block = f"### Example {idx}\nInput:\n{ex.input.strip()}\n\nOutput:\n{ex.output.strip()}"
            if ex.explanation:
                block += f"\n\nWhy:\n{ex.explanation.strip()}"
            ex_blocks.append(block)
        parts.append(_wrap("Examples", "examples", "\n\n".join(ex_blocks), style))
        sections.append("examples")

    if requirements.success_criteria:
        s_body = "\n".join(f"- {s.strip()}" for s in requirements.success_criteria if s.strip())
        if s_body:
            parts.append(_wrap("Success Criteria", "success_criteria", s_body, style))
            sections.append("success_criteria")

    if requirements.failure_handling:
        parts.append(_wrap("Edge Cases & Failure Handling", "failure_handling", requirements.failure_handling, style))
        sections.append("failure_handling")

    assembled = "\n\n".join(parts)
    lint = lint_prompt(
        assembled,
        objective=requirements.objective,
        declared_variables=requirements.input_variables,
        task_type="tool_use" if requirements.tools else "general",
    )

    return BuildPromptResult(
        prompt=assembled,
        sections_included=sections,
        estimated_tokens=estimate_tokens(assembled),
        lint_report=lint,
        used_llm_refinement=False,
    )


async def build_prompt_async(
    requirements: PromptRequirements,
    refine_with_llm: bool = False,
    model_override: Optional[str] = None,
    provider: Optional[object] = None,
) -> BuildPromptResult:
    """Build a prompt deterministically, optionally refining prose with the configured LLM."""
    base = build_prompt(requirements, refine_with_llm=False)
    if not refine_with_llm:
        return base

    from promptmaster.optimization.optimizer import improve_prompt

    opt = await improve_prompt(
        prompt=base.prompt,
        objective=requirements.objective,
        declared_variables=requirements.input_variables,
        provider=provider,  # type: ignore[arg-type]
        model_override=model_override,
    )
    return BuildPromptResult(
        prompt=opt.optimized_prompt,
        sections_included=base.sections_included,
        estimated_tokens=estimate_tokens(opt.optimized_prompt),
        lint_report=opt.optimized_lint,
        used_llm_refinement=True,
        provider_metadata={"provider": opt.provider, "model": opt.model, "changes": opt.changes_made},
    )
