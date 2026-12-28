"""Template rendering with strict required/type variable validation."""
import json
import math
import re
from typing import Any

from promptmaster.analysis.linter import lint_prompt
from promptmaster.models.schemas import RenderedTemplateResult, TemplateVariableSpec
from promptmaster.templates.catalog import get_template


def _check_type(spec: TemplateVariableSpec, value: Any) -> bool:
    if spec.type == "string":
        return isinstance(value, str)
    if spec.type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if spec.type == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))
    if spec.type == "boolean":
        return isinstance(value, bool)
    if spec.type == "list":
        return isinstance(value, list)
    if spec.type == "object":
        return isinstance(value, dict)
    return True


def _format_value(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, indent=2)
    return str(value)


def render_prompt_template(
    template_id: str,
    variables: dict[str, Any] | None = None,
) -> RenderedTemplateResult:
    """Validate supplied variables against the template schema and render the prompt."""
    tmpl = get_template(template_id)
    supplied = dict(variables or {})

    resolved: dict[str, Any] = {}
    missing_required: list[str] = []
    missing_optional: list[str] = []
    type_errors: list[str] = []

    known_names = {v.name for v in tmpl.variables}
    unknown = sorted(set(supplied.keys()) - known_names)
    if unknown:
        raise ValueError(
            f"Unknown variable(s) for template '{tmpl.id}': {', '.join(unknown)}. "
            f"Allowed: {', '.join(sorted(known_names))}"
        )

    for spec in tmpl.variables:
        if spec.name in supplied and supplied[spec.name] is not None:
            val = supplied[spec.name]
            if not _check_type(spec, val):
                type_errors.append(
                    f"'{spec.name}' expected type '{spec.type}', got '{type(val).__name__}'"
                )
            elif spec.type == "string" and spec.required and not val.strip():
                missing_required.append(spec.name)
            else:
                resolved[spec.name] = val
        elif spec.required:
            missing_required.append(spec.name)
        else:
            missing_optional.append(spec.name)
            resolved[spec.name] = spec.default if spec.default is not None else ""

    if missing_required:
        raise ValueError(
            f"Missing required variable(s) for template '{tmpl.id}': {', '.join(missing_required)}"
        )
    if type_errors:
        raise ValueError(
            f"Invalid variable type(s) for template '{tmpl.id}': {'; '.join(type_errors)}"
        )

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in resolved:
            return _format_value(resolved[name])
        return match.group(0)

    rendered = re.sub(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}", _replace, tmpl.template)
    lint = lint_prompt(rendered, task_type=tmpl.category)

    return RenderedTemplateResult(
        template_id=tmpl.id,
        template_version=tmpl.version,
        rendered_prompt=rendered,
        variables_used=resolved,
        missing_optional_variables=missing_optional,
        lint_report=lint,
    )
