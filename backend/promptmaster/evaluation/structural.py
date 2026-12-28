"""
Deterministic Structural Evaluation.

Scores a prompt against any RubricDefinition using purely deterministic checks
derived from the prompt linter and structural signals. Clearly tagged as
`judgment_type="deterministic"` so it is never confused with model judgment.
"""
from promptmaster.models.schemas import CriterionScore, LintReport, RubricDefinition


def score_structurally(
    prompt: str,
    lint: LintReport,
    rubric: RubricDefinition,
) -> tuple[int, list[CriterionScore]]:
    """Compute repeatable deterministic scores for each criterion in the rubric."""
    rule_ids = {f.rule for f in lint.findings}
    criteria_scores: list[CriterionScore] = []

    for c in rubric.criteria:
        ratio = 1.0
        evidence_parts: list[str] = []
        explanation_parts: list[str] = []

        if "empty_prompt" in rule_ids:
            ratio = 0.0
            evidence_parts.append("Empty prompt")
            explanation_parts.append("No text supplied.")
        elif c.name == "clarity":
            if "too_short" in rule_ids:
                ratio -= 0.6
                evidence_parts.append(f"{lint.word_count} words")
                explanation_parts.append("Prompt is too short to express a clear task.")
            if "unclear_objective" in rule_ids:
                ratio -= 0.25
                evidence_parts.append("No action verb detected")
                explanation_parts.append("Missing clear task verb.")
            if "vague_language" in rule_ids:
                ratio -= 0.2
                evidence_parts.append("Vague terms matched")
                explanation_parts.append("Contains subjective wording.")
            if ratio >= 0.99:
                evidence_parts.append("Action verb present; no vague terms flagged")
                explanation_parts.append("Passes deterministic clarity heuristics.")

        elif c.name == "context_completeness":
            if lint.has_role_or_context:
                evidence_parts.append("Role/context marker detected")
            else:
                ratio -= 0.35
                evidence_parts.append("No role/context marker detected")
                explanation_parts.append("Consider adding relevant background or audience.")
            if lint.has_delimiters or lint.word_count < 30:
                evidence_parts.append("Boundary structure appropriate for length")
            else:
                ratio -= 0.2
                evidence_parts.append("No structural delimiters detected")
                explanation_parts.append("Separate context from instructions with headings or tags.")
            if "undefined_variables" in rule_ids:
                ratio -= 0.3
                evidence_parts.append(f"Undefined vars: {', '.join(lint.undefined_variables)}")
                explanation_parts.append("Contains undeclared template variables.")

        elif c.name == "specificity":
            if "too_short" in rule_ids:
                ratio -= 0.55
            if "vague_language" in rule_ids:
                ratio -= 0.25
                evidence_parts.append("Vague words detected")
            if "missing_examples" in rule_ids:
                ratio -= 0.2
                evidence_parts.append("No examples detected for structured task")
            if lint.has_constraints:
                evidence_parts.append("Constraints present")
            else:
                ratio -= 0.2
                evidence_parts.append("No explicit constraints detected")
            if not explanation_parts:
                explanation_parts.append("Deterministic specificity check based on constraints, examples, and absence of vague wording.")

        elif c.name == "instruction_consistency":
            if "conflicting_instructions" in rule_ids:
                ratio -= 0.65
                evidence_parts.append("Contradictory instruction pair matched")
                explanation_parts.append("Resolve conflicting requirements.")
            if "duplicate_instructions" in rule_ids:
                ratio -= 0.2
                evidence_parts.append("Duplicate instruction lines matched")
                explanation_parts.append("Remove redundant repeated lines.")
            if "unused_variables" in rule_ids:
                ratio -= 0.1
                evidence_parts.append(f"Unused declared vars: {', '.join(lint.unused_declared_variables)}")
            if ratio >= 0.99:
                evidence_parts.append("No contradictions or duplicate lines detected")
                explanation_parts.append("Consistent under deterministic rule checks.")

        elif c.name == "constraint_coverage":
            if lint.has_constraints:
                evidence_parts.append("Constraint keywords detected")
            else:
                ratio -= 0.45
                evidence_parts.append("No constraint keywords detected")
                explanation_parts.append("Add relevant boundaries or scope limits if required.")
            if lint.has_injection_risk:
                ratio -= 0.45
                evidence_parts.append("Prompt-injection risk flagged")
                explanation_parts.append("Untrusted text boundary needs hardening.")
            if not explanation_parts:
                explanation_parts.append("Constraint markers present without flagged injection risks.")

        elif c.name == "output_specification":
            if lint.has_output_spec:
                evidence_parts.append("Output format/schema marker detected")
                explanation_parts.append("Explicit output specification found.")
            else:
                ratio -= 0.6
                evidence_parts.append("No output format specification detected")
                explanation_parts.append("Specify expected output format, schema, or length.")

        elif c.name == "tool_use_clarity":
            if "unclear_tool_guidance" in rule_ids:
                ratio -= 0.55
                evidence_parts.append("Tool mentioned without trigger/failure guidance")
                explanation_parts.append("Add trigger conditions, parameter constraints, and failure handling.")
            else:
                evidence_parts.append("Tool guidance check passed")
                explanation_parts.append("Includes tool rules or no unguarded tool reference found.")

        elif c.name == "error_handling":
            if lint.has_error_handling:
                evidence_parts.append("Fallback/edge-case language detected")
                explanation_parts.append("Includes explicit unknown/error handling.")
            else:
                ratio -= 0.55
                evidence_parts.append("No fallback/edge-case marker detected")
                explanation_parts.append("Add guidance for missing info, uncertainty, or errors.")

        elif c.name == "testability":
            signals = sum([lint.has_output_spec, lint.has_constraints, lint.has_error_handling, lint.has_examples])
            ratio = min(1.0, 0.25 + signals * 0.2)
            evidence_parts.append(f"{signals}/4 structural testability markers present")
            explanation_parts.append("Deterministic proxy only; full testability requires rubric/model review or execution tests.")

        else:
            # Custom criterion fallback: neutral structural baseline tied to lint score
            ratio = lint.structural_score / 100.0
            evidence_parts.append(f"Baseline from structural lint score ({lint.structural_score}/100)")
            explanation_parts.append("Custom criterion has no specialized deterministic rule; use model-assisted evaluation for semantic judgment.")

        clamped = max(0.0, min(1.0, ratio))
        pts = int(round(clamped * c.weight))
        criteria_scores.append(
            CriterionScore(
                criterion=c.name,
                score=pts,
                max_score=c.weight,
                judgment_type="deterministic",
                evidence="; ".join(evidence_parts) if evidence_parts else "Rule evaluated",
                explanation=" ".join(explanation_parts) if explanation_parts else "Evaluated deterministically.",
            )
        )

    total_weight = sum(c.max_score for c in criteria_scores) or 100
    total_score = int(round((sum(c.score for c in criteria_scores) / total_weight) * 100))
    return max(0, min(100, total_score)), criteria_scores
