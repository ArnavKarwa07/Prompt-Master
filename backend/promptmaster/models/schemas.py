"""Shared typed Pydantic v2 schemas for the Prompt Master core engine."""
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

Severity = Literal["critical", "high", "medium", "low", "info"]
FindingKind = Literal["issue", "recommendation"]
JudgmentType = Literal["deterministic", "model_judgment", "hybrid"]
TaskDomain = Literal[
    "general",
    "coding",
    "creative",
    "analyst",
    "agent_system",
    "tool_use",
    "rag",
    "extraction",
    "classification",
    "summarization",
]


# ============ Linting / Analysis ============

class LintFinding(BaseModel):
    """A single deterministic finding emitted by the prompt linter."""

    id: str
    rule: str
    severity: Severity
    kind: FindingKind
    location: Optional[str] = None
    explanation: str
    suggested_fix: str


class LintReport(BaseModel):
    """Complete deterministic prompt lint report (zero LLM calls)."""

    prompt_length_chars: int
    estimated_tokens: int
    word_count: int
    detected_variables: list[str] = Field(default_factory=list)
    undefined_variables: list[str] = Field(default_factory=list)
    unused_declared_variables: list[str] = Field(default_factory=list)
    has_output_spec: bool
    has_constraints: bool
    has_examples: bool
    has_delimiters: bool
    has_role_or_context: bool
    has_error_handling: bool
    has_injection_risk: bool
    findings: list[LintFinding] = Field(default_factory=list)
    issue_count: int = 0
    recommendation_count: int = 0
    structural_score: int = Field(ge=0, le=100)
    evaluation_type: Literal["deterministic"] = "deterministic"


# ============ Prompt Construction ============

class ExamplePair(BaseModel):
    """Few-shot input/output demonstration."""

    input: str
    output: str
    explanation: Optional[str] = None


class ToolDefinition(BaseModel):
    """Structured tool specification for tool-use / agent prompts."""

    name: str
    description: str
    parameters: Optional[str] = None
    when_to_use: Optional[str] = None
    failure_behavior: Optional[str] = None


class PromptRequirements(BaseModel):
    """Structured requirements for deterministic prompt construction."""

    objective: str = Field(..., min_length=1)
    task_description: Optional[str] = None
    role: Optional[str] = None
    background: Optional[str] = None
    audience: Optional[str] = None
    input_variables: list[str] = Field(default_factory=list)
    tools: list[ToolDefinition] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    output_format: Optional[str] = None
    examples: list[ExamplePair] = Field(default_factory=list)
    success_criteria: list[str] = Field(default_factory=list)
    failure_handling: Optional[str] = None
    target_environment: Optional[str] = None
    delimiter_style: Literal["markdown", "xml"] = "markdown"
    include_placeholders: bool = True


class BuildPromptResult(BaseModel):
    """Result from deterministic prompt construction (plus optional LLM refinement)."""

    prompt: str
    sections_included: list[str] = Field(default_factory=list)
    estimated_tokens: int
    lint_report: LintReport
    used_llm_refinement: bool = False
    provider_metadata: Optional[dict[str, Any]] = None


# ============ Evaluation & Rubrics ============

class RubricCriterion(BaseModel):
    """Single scored dimension in a rubric."""

    name: str
    weight: int = Field(..., gt=0)
    description: str
    judgment_type: JudgmentType = "hybrid"


class RubricDefinition(BaseModel):
    """Versioned evaluation rubric."""

    id: str
    name: str
    version: str = "1.0.0"
    description: str
    domain: str = "general"
    criteria: list[RubricCriterion]

    @field_validator("criteria")
    @classmethod
    def _validate_criteria(cls, value: list[RubricCriterion]) -> list[RubricCriterion]:
        if not value:
            raise ValueError("Rubric must define at least one criterion")
        seen: set[str] = set()
        for c in value:
            if c.name in seen:
                raise ValueError(f"Duplicate rubric criterion name: '{c.name}'")
            seen.add(c.name)
        return value

    @property
    def total_weight(self) -> int:
        return sum(c.weight for c in self.criteria)


class CriterionScore(BaseModel):
    """Score + evidence for a single evaluation criterion."""

    criterion: str
    score: int = Field(..., ge=0)
    max_score: int = Field(..., gt=0)
    judgment_type: JudgmentType
    evidence: str
    explanation: str


class EvaluationResult(BaseModel):
    """Transparent evaluation separating deterministic checks and model judgments."""

    rubric_id: str
    rubric_version: str
    structural_score: int = Field(..., ge=0, le=100)
    model_score: Optional[int] = Field(default=None, ge=0, le=100)
    structural_criteria: list[CriterionScore] = Field(default_factory=list)
    model_criteria: list[CriterionScore] = Field(default_factory=list)
    model_summary: Optional[str] = None
    lint_report: LintReport
    provider: Optional[str] = None
    model: Optional[str] = None
    failover_from: Optional[str] = None
    latency_ms: Optional[float] = None
    assumptions: list[str] = Field(default_factory=list)
    warning: Optional[str] = None


# ============ Optimization ============

class OptimizationResult(BaseModel):
    """Result from intent-preserving prompt optimization."""

    original_prompt: str
    optimized_prompt: str
    objective: str
    change_summary: str
    changes_made: list[str] = Field(default_factory=list)
    diff: str
    original_lint: LintReport
    optimized_lint: LintReport
    provider: str
    model: str
    failover_from: Optional[str] = None
    latency_ms: Optional[float] = None
    assumptions: list[str] = Field(default_factory=list)
    token_delta: int
    usage: Optional[dict[str, int]] = None


# ============ Test Cases, Experiments & Comparison ============

class TestCase(BaseModel):
    """Single prompt evaluation test case."""

    __test__ = False  # Prevent pytest from collecting this Pydantic schema as a test class.

    id: str
    input_variables: dict[str, Any] = Field(default_factory=dict)
    user_input: Optional[str] = None
    expected_contains: list[str] = Field(default_factory=list)
    expected_not_contains: list[str] = Field(default_factory=list)
    expected_json: bool = False
    description: Optional[str] = None


class TestCaseResult(BaseModel):
    """Execution result for one prompt against one test case."""

    test_case_id: str
    prompt_label: str
    rendered_prompt: str
    provider: Optional[str] = None
    model: Optional[str] = None
    output: Optional[str] = None
    latency_ms: Optional[float] = None
    usage: Optional[dict[str, int]] = None
    checks_passed: bool
    failed_checks: list[str] = Field(default_factory=list)
    error: Optional[str] = None


class TestRunReport(BaseModel):
    """Repeatable experiment report for prompt test execution."""

    provider: str
    model: str
    temperature: float
    max_tokens: Optional[int] = None
    total_cases: int
    passed_cases: int
    failed_cases: int
    error_cases: int
    pass_rate: float
    avg_latency_ms: Optional[float] = None
    total_tokens: Optional[int] = None
    tokens_partial: bool = False
    results: list[TestCaseResult] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class PromptCandidate(BaseModel):
    """Named prompt candidate for comparison or testing."""

    label: str
    prompt: str


class CandidateComparisonEntry(BaseModel):
    """Per-candidate metrics in a comparison report."""

    label: str
    structural_score: int
    model_score: Optional[int] = None
    issue_count: int
    recommendation_count: int
    estimated_tokens: int
    pass_rate: Optional[float] = None
    avg_latency_ms: Optional[float] = None
    total_tokens: Optional[int] = None
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)


class ComparisonReport(BaseModel):
    """Comparison across two or more prompt candidates."""

    objective: str
    rubric_id: str
    rubric_version: str
    comparison_mode: Literal["structural", "structural_and_execution"]
    candidates: list[CandidateComparisonEntry] = Field(default_factory=list)
    recommended_label: Optional[str] = None
    recommendation_reason: str
    test_runs: list[TestRunReport] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


# ============ Templates ============

class TemplateVariableSpec(BaseModel):
    """Schema metadata for a template variable."""

    name: str
    type: Literal["string", "integer", "number", "boolean", "list", "object"] = "string"
    required: bool = True
    description: str = ""
    default: Optional[Any] = None


class PromptTemplate(BaseModel):
    """Reusable versioned prompt template."""

    id: str
    name: str
    category: str
    version: str = "1.0.0"
    description: str
    intended_use: str
    variables: list[TemplateVariableSpec] = Field(default_factory=list)
    template: str
    example_variables: dict[str, Any] = Field(default_factory=dict)
    expected_output_format: str


class RenderedTemplateResult(BaseModel):
    """Rendered template output with validation metadata."""

    template_id: str
    template_version: str
    rendered_prompt: str
    variables_used: dict[str, Any]
    missing_optional_variables: list[str] = Field(default_factory=list)
    lint_report: LintReport


# ============ Knowledge ============

class KnowledgeSource(BaseModel):
    """Entry in the authoritative knowledge source index."""

    id: str
    name: str
    url: str
    source_type: str
    date_published: Optional[str] = None
    last_verified: str
    sections: list[str] = Field(default_factory=list)
    claims: list[str] = Field(default_factory=list)


class KnowledgeDocument(BaseModel):
    """Reference markdown document exposed by the toolkit and MCP resources."""

    id: str
    title: str
    category: Literal[
        "foundational",
        "techniques",
        "evaluation",
        "security",
        "provider_specific",
        "context_engineering",
        "tool_calling",
    ]
    uri: str
    summary: str
    content: str
    last_verified: str
