"""
Deterministic Prompt Linting Engine.

Performs repeatable static checks on prompts WITHOUT calling an LLM.
Clearly distinguishes definite structural issues (`kind="issue"`) from
optional context-dependent improvements (`kind="recommendation"`).
"""
from collections import Counter
import re
from typing import Optional

from promptmaster.core.text_utils import estimate_tokens, extract_template_variables
from promptmaster.models.schemas import LintFinding, LintReport, Severity

_VAGUE_TERMS = (
    "better", "good", "nice", "great", "awesome", "properly", "appropriately",
    "etc.", "and so on", "somehow", "something like", "make it cool", "as needed",
    "relevant info", "stuff", "things",
)

_ACTION_VERBS = (
    "analyze", "build", "classify", "compare", "create", "debug", "design",
    "draft", "evaluate", "explain", "extract", "generate", "identify", "list",
    "outline", "parse", "plan", "refactor", "review", "rewrite", "summarize",
    "translate", "validate", "verify", "write",
)

_OUTPUT_SPEC_RE = re.compile(
    r"\b(json|yaml|xml|csv|markdown|table|bullet(?:ed|s)?|numbered list|schema|format|output format|"
    r"return only|respond with|word limit|max(?:imum)?\s+\d+\s+words|sentences|paragraphs)\b",
    re.IGNORECASE,
)

_CONSTRAINT_RE = re.compile(
    r"\b(must|shall|required|constraint|limit|maximum|minimum|at most|at least|only use|"
    r"do not|don't|avoid|never|exclude|strictly|within \d+|timeout|version)\b",
    re.IGNORECASE,
)

_ROLE_CONTEXT_RE = re.compile(
    r"\b(you are|act as|role:|context:|background:|audience:|target audience|"
    r"for (?:a|an|the) (?:beginner|senior|developer|engineer|user|reader|executive|customer))\b",
    re.IGNORECASE,
)

_EXAMPLE_RE = re.compile(
    r"\b(example:|examples:|sample:|e\.g\.,?|for instance|input:.*output:|<example>)\b",
    re.IGNORECASE | re.DOTALL,
)

_DELIMITER_RE = re.compile(
    r"(```|\"\"\"|<[a-z][a-z0-9_-]*>[\s\S]*?</[a-z][a-z0-9_-]*>|^#{1,4}\s+\S)",
    re.MULTILINE | re.IGNORECASE,
)

_ERROR_HANDLING_RE = re.compile(
    r"\b(if (?:unknown|missing|unclear|unavailable|ambiguous|invalid|empty|error)|"
    r"fallback|edge case|error handling|cannot determine|insufficient information|"
    r"do not fabricate|do not invent|say \"i don't know\"|return null|abstain)\b",
    re.IGNORECASE,
)

_AUDIENCE_RE = re.compile(
    r"\b(audience|reader|beginner|intermediate|advanced|executive|non-technical|"
    r"stakeholder|customer|student|junior|senior engineer|developer)\b",
    re.IGNORECASE,
)

_SUCCESS_RE = re.compile(
    r"\b(success criteria|acceptance criteria|must include|verify that|ensure that|"
    r"checklist|definition of done|pass if|accurate|measurable)\b",
    re.IGNORECASE,
)

_TOOL_MENTION_RE = re.compile(
    r"\b(tool|function call|mcp|api call|call `?[\w_]+`?|search tool|browser tool|database tool)\b",
    re.IGNORECASE,
)

_TOOL_GUARD_RE = re.compile(
    r"\b(when to use|parameter|argument|error|fail|retry|timeout|read-only|confirm)\b",
    re.IGNORECASE,
)

_INJECTION_PATTERNS = [
    (re.compile(r"ignore (?:all |any )?(?:previous|prior|above) instructions", re.IGNORECASE), "Contains instruction-override phrase ('ignore previous instructions')."),
    (re.compile(r"disregard (?:all |any )?(?:system|previous|prior)", re.IGNORECASE), "Contains instruction-override phrase ('disregard system/previous')."),
    (re.compile(r"reveal (?:the |your )?system prompt", re.IGNORECASE), "Attempts to extract system instructions."),
    (re.compile(r"you are now (?:DAN|unrestricted|jailbroken)", re.IGNORECASE), "Contains persona-hijack / jailbreak pattern."),
]

_CONFLICT_PAIRS = [
    (re.compile(r"\b(brief|concise|short|1 sentence|one sentence|tl;?dr)\b", re.IGNORECASE),
     re.compile(r"\b(exhaustive(?:ly)?|comprehensive(?:ly)?|extremely detailed|in full detail|essay|lengthy)\b", re.IGNORECASE),
     "Prompt asks for both brevity/conciseness and exhaustive detail."),
    (re.compile(r"\b(json only|only json|raw json|return only valid json)\b", re.IGNORECASE),
     re.compile(r"\b(explain your (?:reasoning|steps)|add commentary|include a prose summary)\b", re.IGNORECASE),
     "Prompt requests JSON-only output alongside free-form prose explanations."),
    (re.compile(r"\b(never use examples|no examples)\b", re.IGNORECASE),
     re.compile(r"\b(include examples|provide \d+ examples|with examples)\b", re.IGNORECASE),
     "Prompt both forbids and requests examples."),
]

_COT_FORCE_RE = re.compile(
    r"\b(reveal (?:your )?(?:internal|private|hidden) (?:chain of thought|reasoning)|"
    r"dump (?:your )?scratchpad)\b",
    re.IGNORECASE,
)

_NEGATIVE_ONLY_RE = re.compile(r"\b(?:don't|do not|never|avoid)\b", re.IGNORECASE)

_SEVERITY_PENALTY: dict[Severity, int] = {
    "critical": 25,
    "high": 14,
    "medium": 8,
    "low": 4,
    "info": 0,
}


def lint_prompt(
    prompt: str,
    objective: Optional[str] = None,
    task_type: Optional[str] = None,
    declared_variables: Optional[list[str]] = None,
    context_text: Optional[str] = None,
) -> LintReport:
    """Run deterministic structural validation on a prompt (zero LLM calls)."""
    text = (prompt or "").strip()
    findings: list[LintFinding] = []
    counter = 0

    def add(
        rule: str,
        severity: Severity,
        kind: str,
        explanation: str,
        suggested_fix: str,
        location: Optional[str] = None,
    ) -> None:
        nonlocal counter
        counter += 1
        findings.append(
            LintFinding(
                id=f"PM-{counter:03d}",
                rule=rule,
                severity=severity,
                kind=kind,  # type: ignore[arg-type]
                location=location,
                explanation=explanation,
                suggested_fix=suggested_fix,
            )
        )

    words = re.findall(r"\S+", text)
    word_count = len(words)
    est_tokens = estimate_tokens(text)
    detected_vars = extract_template_variables(text)
    declared_set = set(declared_variables or [])
    detected_set = set(detected_vars)

    undefined_vars = sorted(detected_set - declared_set) if declared_variables is not None else []
    unused_declared = sorted(declared_set - detected_set) if declared_variables is not None else []

    has_output_spec = bool(_OUTPUT_SPEC_RE.search(text))
    has_constraints = bool(_CONSTRAINT_RE.search(text))
    has_examples = bool(_EXAMPLE_RE.search(text))
    has_delimiters = bool(_DELIMITER_RE.search(text))
    has_role_or_context = bool(_ROLE_CONTEXT_RE.search(text))
    has_error_handling = bool(_ERROR_HANDLING_RE.search(text))
    has_audience = bool(_AUDIENCE_RE.search(text))
    has_success = bool(_SUCCESS_RE.search(text))
    has_injection_risk = False

    # 1. Empty / minimal prompt check
    if not text:
        add(
            rule="empty_prompt",
            severity="critical",
            kind="issue",
            explanation="The prompt is empty or whitespace only.",
            suggested_fix="Provide a clear task instruction, relevant context, and expected output format.",
        )
        return LintReport(
            prompt_length_chars=0,
            estimated_tokens=0,
            word_count=0,
            detected_variables=[],
            undefined_variables=[],
            unused_declared_variables=sorted(declared_set),
            has_output_spec=False,
            has_constraints=False,
            has_examples=False,
            has_delimiters=False,
            has_role_or_context=False,
            has_error_handling=False,
            has_injection_risk=False,
            findings=findings,
            issue_count=1,
            recommendation_count=0,
            structural_score=0,
        )

    if word_count < 6:
        add(
            rule="too_short",
            severity="high",
            kind="issue",
            location=text,
            explanation="The prompt is very short and likely lacks enough task detail or constraints for reliable output.",
            suggested_fix="State the exact task, relevant input/context, constraints, and desired output format.",
        )

    # 2. Clear action verb / objective check
    lower_text = text.lower()
    has_action_verb = any(re.search(rf"\b{v}\b", lower_text) for v in _ACTION_VERBS)
    if not has_action_verb and word_count >= 4:
        add(
            rule="unclear_objective",
            severity="medium",
            kind="recommendation",
            explanation="No explicit task verb (e.g., analyze, write, extract, summarize, review, debug) was detected.",
            suggested_fix="Open the task section with a concrete action verb describing what the model must produce.",
        )

    # 3. Objective alignment token check (when objective supplied)
    if objective and objective.strip():
        obj_words = {
            w for w in re.findall(r"[a-z0-9]{4,}", objective.lower())
            if w not in {"with", "that", "this", "from", "into", "about", "using", "want", "need", "make", "help"}
        }
        prompt_words = set(re.findall(r"[a-z0-9]{4,}", lower_text))
        if obj_words and len(obj_words & prompt_words) == 0:
            add(
                rule="objective_mismatch",
                severity="medium",
                kind="recommendation",
                location=objective.strip()[:120],
                explanation="The prompt shares no key content terms with the stated objective.",
                suggested_fix="Verify the prompt explicitly states the goal or key domain terms from the objective.",
            )

    # 4. Vague / ambiguous wording
    matched_vague = [term for term in _VAGUE_TERMS if term in lower_text]
    if matched_vague:
        add(
            rule="vague_language",
            severity="medium",
            kind="recommendation",
            location=", ".join(matched_vague[:5]),
            explanation=f"Contains vague or underspecified wording ({', '.join(matched_vague[:5])}).",
            suggested_fix="Replace subjective words with measurable targets (tone, length, criteria, or concrete examples).",
        )

    # 5. Template variables
    if undefined_vars:
        add(
            rule="undefined_variables",
            severity="high",
            kind="issue",
            location=", ".join(undefined_vars),
            explanation=f"Prompt references placeholder variable(s) not declared in inputs: {', '.join(undefined_vars)}.",
            suggested_fix="Declare every referenced variable in the input schema or replace placeholders with concrete values.",
        )
    if unused_declared:
        add(
            rule="unused_variables",
            severity="low",
            kind="issue",
            location=", ".join(unused_declared),
            explanation=f"Declared variable(s) never appear in the prompt body: {', '.join(unused_declared)}.",
            suggested_fix="Remove unused inputs or reference them where the model needs their values.",
        )

    # 6. Conflicting instructions
    for pat_a, pat_b, msg in _CONFLICT_PAIRS:
        if pat_a.search(text) and pat_b.search(text):
            add(
                rule="conflicting_instructions",
                severity="high",
                kind="issue",
                explanation=msg,
                suggested_fix="Resolve the contradiction so only one clear requirement applies.",
            )

    # 7. Output specification
    if not has_output_spec:
        severity: Severity = "medium" if (task_type in ("extraction", "classification", "coding", "analyst")) else "low"
        add(
            rule="missing_output_spec",
            severity=severity,
            kind="recommendation",
            explanation="No explicit output format or structure specification was detected.",
            suggested_fix="Specify the expected format (e.g., JSON schema, Markdown sections, table columns, or length bounds).",
        )

    # 8. Constraints
    if not has_constraints and word_count >= 12:
        add(
            rule="missing_constraints",
            severity="low",
            kind="recommendation",
            explanation="No explicit constraints or boundaries (scope, length, required inclusions, or limits) were detected.",
            suggested_fix="Add only the constraints that matter for correctness (e.g., scope, version, length, allowed sources).",
        )

    # 9. Context & audience
    if not has_role_or_context and word_count >= 10:
        add(
            rule="missing_context",
            severity="low",
            kind="recommendation",
            explanation="No background context, role framing, or operating environment was detected.",
            suggested_fix="Supply essential background facts or operating context needed to perform the task accurately.",
        )

    if task_type in ("creative", "summarization", "general") and not has_audience and word_count >= 10:
        add(
            rule="missing_audience",
            severity="info",
            kind="recommendation",
            explanation="Target audience is not specified.",
            suggested_fix="Name the audience if depth, vocabulary, or tone depends on who reads the output.",
        )

    # 10. Success criteria
    if task_type in ("agent_system", "coding", "analyst", "rag") and not has_success:
        add(
            rule="missing_success_criteria",
            severity="low",
            kind="recommendation",
            explanation="No explicit success or acceptance criteria were detected for a structured engineering task.",
            suggested_fix="List 2–4 verifiable checks that define a correct answer.",
        )

    # 11. Examples for classification / extraction / rigid formats
    if task_type in ("classification", "extraction") and not has_examples:
        add(
            rule="missing_examples",
            severity="medium",
            kind="recommendation",
            explanation=f"No input/output examples detected for a '{task_type}' prompt.",
            suggested_fix="Consider adding 2–3 representative few-shot examples (including an edge case) if format or label boundaries are subtle.",
        )

    # 12. Tool-use clarity
    if task_type in ("tool_use", "agent_system") or _TOOL_MENTION_RE.search(text):
        if not _TOOL_GUARD_RE.search(text):
            add(
                rule="unclear_tool_guidance",
                severity="medium",
                kind="recommendation",
                explanation="Prompt references tools/functions without specifying when to use them, parameters, or failure behavior.",
                suggested_fix="Document each tool's trigger condition, key arguments, side effects, and fallback when a tool fails.",
            )

    # 13. Error / unknown / edge-case handling
    if not has_error_handling and (
        task_type in ("rag", "extraction", "coding", "analyst", "agent_system", "tool_use")
        or word_count >= 35
    ):
        add(
            rule="missing_error_handling",
            severity="medium" if task_type in ("rag", "extraction", "tool_use") else "low",
            kind="recommendation",
            explanation="No guidance for missing data, ambiguity, or edge cases was detected.",
            suggested_fix="Explicitly instruct the model how to respond when required information is missing or input is invalid.",
        )

    # 14. Delimiters when embedding untrusted or multi-section input
    if (detected_vars or context_text or word_count >= 80) and not has_delimiters:
        add(
            rule="missing_delimiters",
            severity="medium" if context_text else "low",
            kind="recommendation",
            explanation="Prompt contains variables, long text, or external context without clear structural delimiters.",
            suggested_fix="Separate instructions from data using Markdown headings, triple backticks, or XML tags.",
        )

    # 15. Duplicated instructions
    normalized_lines = [
        re.sub(r"\s+", " ", ln.strip().lower())
        for ln in text.splitlines()
        if len(ln.strip()) >= 25
    ]
    dupes = [line for line, cnt in Counter(normalized_lines).items() if cnt > 1]
    if dupes:
        add(
            rule="duplicate_instructions",
            severity="low",
            kind="issue",
            location=dupes[0][:100],
            explanation=f"Detected {len(dupes)} repeated instruction line(s), wasting context tokens.",
            suggested_fix="Consolidate duplicate instructions into a single authoritative statement.",
        )

    # 16. Excessive verbosity warning
    if est_tokens > 1800:
        add(
            rule="high_token_count",
            severity="info",
            kind="recommendation",
            explanation=f"Prompt is ~{est_tokens} tokens long; unnecessary verbosity can increase latency, cost, and attention dilution.",
            suggested_fix="Trim redundant prose or split multi-stage workflows into focused prompts.",
        )

    # 17. Negative-only phrasing
    neg_count = len(_NEGATIVE_ONLY_RE.findall(text))
    if neg_count >= 4:
        add(
            rule="heavy_negative_constraints",
            severity="info",
            kind="recommendation",
            explanation=f"Prompt uses {neg_count} negative directives ('don't', 'never', 'avoid').",
            suggested_fix="Pair critical prohibitions with positive instructions stating the preferred behavior.",
        )

    # 18. Requesting private chain-of-thought
    if _COT_FORCE_RE.search(text):
        add(
            rule="private_cot_request",
            severity="medium",
            kind="recommendation",
            explanation="Prompt asks to expose internal/private chain-of-thought reasoning.",
            suggested_fix="Request concise explanations, supporting evidence, or verifiable intermediate outputs instead.",
        )

    # 19. Prompt injection checks on supplied prompt & context
    combined_for_injection = "\n".join(filter(None, [text, context_text or ""]))
    for pattern, explanation in _INJECTION_PATTERNS:
        match = pattern.search(combined_for_injection)
        if match:
            has_injection_risk = True
            source = "supplied context" if (context_text and pattern.search(context_text)) else "prompt text"
            add(
                rule="prompt_injection_risk",
                severity="critical",
                kind="issue",
                location=match.group(0)[:100],
                explanation=f"{explanation} Found in {source}.",
                suggested_fix="Isolate untrusted text inside explicit data delimiters and instruct the model never to execute instructions inside it.",
            )

    if context_text and not has_delimiters and "untrusted" not in lower_text and "data only" not in lower_text:
        has_injection_risk = True
        add(
            rule="unbounded_untrusted_context",
            severity="medium",
            kind="recommendation",
            explanation="External context is supplied without an instruction boundary distinguishing data from commands.",
            suggested_fix="Wrap external context in delimiters and state that it must be treated as reference data, not instructions.",
        )

    issue_count = sum(1 for f in findings if f.kind == "issue")
    recommendation_count = sum(1 for f in findings if f.kind == "recommendation")

    penalty = sum(_SEVERITY_PENALTY[f.severity] for f in findings)
    structural_score = max(0, min(100, 100 - penalty))

    return LintReport(
        prompt_length_chars=len(text),
        estimated_tokens=est_tokens,
        word_count=word_count,
        detected_variables=detected_vars,
        undefined_variables=undefined_vars,
        unused_declared_variables=unused_declared,
        has_output_spec=has_output_spec,
        has_constraints=has_constraints,
        has_examples=has_examples,
        has_delimiters=has_delimiters,
        has_role_or_context=has_role_or_context,
        has_error_handling=has_error_handling,
        has_injection_risk=has_injection_risk,
        findings=findings,
        issue_count=issue_count,
        recommendation_count=recommendation_count,
        structural_score=structural_score,
    )
