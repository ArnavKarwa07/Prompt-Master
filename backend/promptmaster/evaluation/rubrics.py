"""
Versioned Evaluation Rubrics.

Separates reusable domain rubrics from any hardcoded LLM prompt string.
Users can also supply custom RubricDefinition objects to evaluate_prompt().
"""
from typing import Optional

from promptmaster.models.schemas import RubricCriterion, RubricDefinition

RUBRIC_VERSION = "2.0.0"

_RUBRICS: list[RubricDefinition] = [
    RubricDefinition(
        id="general",
        name="General Prompt Engineering Rubric",
        version=RUBRIC_VERSION,
        domain="general",
        description="Balanced rubric evaluating clarity, context, specificity, consistency, constraints, output format, error handling, and testability.",
        criteria=[
            RubricCriterion(name="clarity", weight=15, description="Instructions use direct, unambiguous language and clear action verbs.", judgment_type="hybrid"),
            RubricCriterion(name="context_completeness", weight=15, description="Supplies the necessary background, audience, and scope to execute the task.", judgment_type="hybrid"),
            RubricCriterion(name="specificity", weight=15, description="Requirements are concrete and measurable rather than vague or subjective.", judgment_type="hybrid"),
            RubricCriterion(name="instruction_consistency", weight=10, description="Free of contradictions or competing instructions.", judgment_type="deterministic"),
            RubricCriterion(name="constraint_coverage", weight=10, description="States relevant boundaries without unnecessary bloat.", judgment_type="hybrid"),
            RubricCriterion(name="output_specification", weight=15, description="Clearly defines expected output structure, schema, or length.", judgment_type="hybrid"),
            RubricCriterion(name="error_handling", weight=10, description="Addresses missing inputs, uncertainty, or edge cases.", judgment_type="hybrid"),
            RubricCriterion(name="testability", weight=10, description="Defines verifiable criteria so outputs can be evaluated repeatably.", judgment_type="model_judgment"),
        ],
    ),
    RubricDefinition(
        id="coding",
        name="Software Engineering & Code Prompt Rubric",
        version=RUBRIC_VERSION,
        domain="coding",
        description="Evaluates prompts for code generation, debugging, refactoring, and code review.",
        criteria=[
            RubricCriterion(name="clarity", weight=10, description="Exact coding task or bug symptom is unambiguous.", judgment_type="hybrid"),
            RubricCriterion(name="context_completeness", weight=20, description="Language, versions, frameworks, and relevant snippets/errors are provided.", judgment_type="hybrid"),
            RubricCriterion(name="specificity", weight=15, description="Functional requirements and interface contracts are concrete.", judgment_type="hybrid"),
            RubricCriterion(name="instruction_consistency", weight=10, description="No conflicting style, runtime, or requirement constraints.", judgment_type="deterministic"),
            RubricCriterion(name="constraint_coverage", weight=15, description="Covers compatibility, security, performance, or dependency limits.", judgment_type="hybrid"),
            RubricCriterion(name="output_specification", weight=10, description="Expected code structure, diff, or explanation format is stated.", judgment_type="hybrid"),
            RubricCriterion(name="error_handling", weight=10, description="Edge cases, invalid inputs, and failure handling are specified.", judgment_type="hybrid"),
            RubricCriterion(name="testability", weight=10, description="Includes acceptance criteria or expected tests/assertions.", judgment_type="model_judgment"),
        ],
    ),
    RubricDefinition(
        id="creative",
        name="Creative & Content Prompt Rubric",
        version=RUBRIC_VERSION,
        domain="creative",
        description="Evaluates writing, marketing copy, storytelling, and editorial prompts.",
        criteria=[
            RubricCriterion(name="clarity", weight=15, description="Core creative task and desired emotional/informational outcome are clear.", judgment_type="hybrid"),
            RubricCriterion(name="context_completeness", weight=15, description="Audience, channel, brand voice, or narrative setting are defined.", judgment_type="hybrid"),
            RubricCriterion(name="specificity", weight=20, description="Tone, style, perspective, and concrete details are well-specified.", judgment_type="hybrid"),
            RubricCriterion(name="instruction_consistency", weight=10, description="No contradictory tone, style, or length demands.", judgment_type="deterministic"),
            RubricCriterion(name="constraint_coverage", weight=15, description="Length, forbidden clichés, or must-include elements are clear.", judgment_type="hybrid"),
            RubricCriterion(name="output_specification", weight=15, description="Format, structure, and length bounds are explicit.", judgment_type="hybrid"),
            RubricCriterion(name="testability", weight=10, description="Clear quality criteria make outputs reviewable against the brief.", judgment_type="model_judgment"),
        ],
    ),
    RubricDefinition(
        id="analyst",
        name="Data Analysis & Research Rubric",
        version=RUBRIC_VERSION,
        domain="analyst",
        description="Evaluates analytical, SQL, statistical, reporting, and research synthesis prompts.",
        criteria=[
            RubricCriterion(name="clarity", weight=10, description="Decision question or hypothesis is stated clearly.", judgment_type="hybrid"),
            RubricCriterion(name="context_completeness", weight=20, description="Data schema, source definitions, timeframe, and limitations are clear.", judgment_type="hybrid"),
            RubricCriterion(name="specificity", weight=15, description="Analysis method, comparisons, and KPIs are concrete.", judgment_type="hybrid"),
            RubricCriterion(name="instruction_consistency", weight=10, description="No contradictory scoping or output rules.", judgment_type="deterministic"),
            RubricCriterion(name="constraint_coverage", weight=10, description="Scope bounds, citation requirements, and assumptions are explicit.", judgment_type="hybrid"),
            RubricCriterion(name="output_specification", weight=15, description="Report sections, tables, or structured fields are defined.", judgment_type="hybrid"),
            RubricCriterion(name="error_handling", weight=10, description="Handles missing values, sparse samples, and uncertainty explicitly.", judgment_type="hybrid"),
            RubricCriterion(name="testability", weight=10, description="Findings can be audited back to supplied evidence.", judgment_type="model_judgment"),
        ],
    ),
    RubricDefinition(
        id="agent_system",
        name="Agent System Prompt Rubric",
        version=RUBRIC_VERSION,
        domain="agent_system",
        description="Evaluates system instructions for tool-using and autonomous agents.",
        criteria=[
            RubricCriterion(name="clarity", weight=10, description="Agent role, primary objective, and scope are unambiguous.", judgment_type="hybrid"),
            RubricCriterion(name="context_completeness", weight=10, description="Operating environment and instruction hierarchy are clear.", judgment_type="hybrid"),
            RubricCriterion(name="instruction_consistency", weight=10, description="No conflicting rules or policy loops.", judgment_type="deterministic"),
            RubricCriterion(name="constraint_coverage", weight=15, description="Safety boundaries, confirmations, and forbidden actions are defined.", judgment_type="hybrid"),
            RubricCriterion(name="tool_use_clarity", weight=20, description="Tool trigger conditions, parameter guidance, and side effects are explicit.", judgment_type="hybrid"),
            RubricCriterion(name="output_specification", weight=10, description="Response style and handoff format are clear.", judgment_type="hybrid"),
            RubricCriterion(name="error_handling", weight=15, description="Covers tool failures, prompt injection boundaries, and abstention.", judgment_type="hybrid"),
            RubricCriterion(name="testability", weight=10, description="Behavioral expectations can be verified with golden scenarios.", judgment_type="model_judgment"),
        ],
    ),
    RubricDefinition(
        id="tool_use",
        name="Tool Description & Schema Rubric",
        version=RUBRIC_VERSION,
        domain="tool_use",
        description="Evaluates tool/function descriptions and MCP tool specifications.",
        criteria=[
            RubricCriterion(name="clarity", weight=15, description="Tool name and summary clearly state what the tool does.", judgment_type="hybrid"),
            RubricCriterion(name="tool_use_clarity", weight=25, description="Documents when to call, when not to call, and side effects.", judgment_type="hybrid"),
            RubricCriterion(name="specificity", weight=20, description="Parameter types, defaults, formats, and constraints are unambiguous.", judgment_type="hybrid"),
            RubricCriterion(name="instruction_consistency", weight=10, description="Description matches parameter schema without contradictions.", judgment_type="deterministic"),
            RubricCriterion(name="output_specification", weight=15, description="Return structure and key fields are described clearly.", judgment_type="hybrid"),
            RubricCriterion(name="error_handling", weight=15, description="Error cases and recovery expectations are specified.", judgment_type="hybrid"),
        ],
    ),
    RubricDefinition(
        id="rag",
        name="RAG & Grounded Synthesis Rubric",
        version=RUBRIC_VERSION,
        domain="rag",
        description="Evaluates retrieval-augmented synthesis and citation prompts.",
        criteria=[
            RubricCriterion(name="clarity", weight=10, description="Question and grounding requirement are unambiguous.", judgment_type="hybrid"),
            RubricCriterion(name="context_completeness", weight=15, description="Delimits retrieved passages with source IDs clearly.", judgment_type="hybrid"),
            RubricCriterion(name="instruction_consistency", weight=10, description="No instruction mixing untrusted context with commands.", judgment_type="deterministic"),
            RubricCriterion(name="constraint_coverage", weight=15, description="Restricts answers strictly to retrieved evidence.", judgment_type="hybrid"),
            RubricCriterion(name="output_specification", weight=15, description="Specifies citation format and answer structure.", judgment_type="hybrid"),
            RubricCriterion(name="error_handling", weight=20, description="Explicit abstention rule when retrieved context is insufficient or conflicting.", judgment_type="hybrid"),
            RubricCriterion(name="testability", weight=15, description="Claims can be traced deterministically to cited passages.", judgment_type="model_judgment"),
        ],
    ),
]

_RUBRIC_MAP: dict[str, RubricDefinition] = {r.id: r for r in _RUBRICS}


def list_rubrics() -> list[RubricDefinition]:
    return list(_RUBRICS)


def get_rubric(rubric_id: str = "general") -> RubricDefinition:
    key = (rubric_id or "general").strip().lower()
    if key not in _RUBRIC_MAP:
        raise KeyError(
            f"Unknown rubric '{rubric_id}'. Available: {', '.join(sorted(_RUBRIC_MAP))}"
        )
    return _RUBRIC_MAP[key]
