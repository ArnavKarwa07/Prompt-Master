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

_VAGUE_TERM_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (
        term,
        re.compile(
            r"(?<![\w-])etc\.(?![\w-])" if term == "etc." else rf"(?<![\w-]){re.escape(term)}(?![\w-])",
            re.IGNORECASE,
        ),
    )
    for term in _VAGUE_TERMS
)

_ACTION_VERBS = (
    "analyze", "answer", "audit", "build", "check", "classify", "compare",
    "create", "debug", "design", "diagnose", "document", "draft", "evaluate",
    "explain", "extract", "fix", "generate", "identify", "inspect", "list",
    "optimize", "outline", "parse", "plan", "propose", "refactor", "report",
    "resolve", "review", "rewrite", "run", "summarize", "synthesize", "test",
    "translate", "validate", "verify", "write",
)

_OUTPUT_SPEC_RE = re.compile(
    r"\b(json|yaml|xml|csv|markdown|table|bullet(?:ed|s)?|numbered list|schema|format|output format|"
    r"return only|respond with|word limit|max(?:imum)?\s+\d+\s+words|sentences|paragraphs|"
    r"citation(?:s)?|inline bracketed|communication style|output style|checklist)\b",
    re.IGNORECASE,
)

_CONSTRAINT_RE = re.compile(
    r"\b(must|shall|required|constraint|limit|maximum|minimum|at most|at least|only use|"
    r"strictly|only (?:report|answer|use|concrete|valid|one|json|the)|report only|"
    r"ground (?:every|all)|do not|don't|avoid|never|exclude|within \d+|timeout|version|"
    r"length limit|preserve:)\b",
    re.IGNORECASE,
)

_ROLE_CONTEXT_RE = re.compile(
    r"(?:\b(?:you are|act as|target audience|for (?:a|an|the) "
    r"(?:beginner|senior|developer|engineer|user|reader|executive|customer|manager|team))\b"
    r"|(?:^|[\s(])(?:role|context|background|audience|persona|environment)\s*:"
    r"|^#{1,4}\s+[^\n]*\b(?:role|context|background|audience|current state|working state|"
    r"sources|source text|document|reference|code under review|focus areas|labels|input|tool)\b)",
    re.IGNORECASE | re.MULTILINE,
)

_EXAMPLE_RE = re.compile(
    r"(?:<example\b[^>]*>|(?:^|[\s(])(?:examples?|sample)\s*:|"
    r"\be\.g\.(?!\w)|\bfor instance\b|"
    r"^#{1,4}\s+(?:(?:boundary|few[- ]shot)\s+)?examples?\b)",
    re.IGNORECASE | re.MULTILINE,
)

_SIMPLE_DELIMITER_RE = re.compile(
    r"(```|\"\"\"|^#{1,4}\s+\S)",
    re.MULTILINE,
)

_XML_OPEN_TAG_RE = re.compile(r"<([a-z][a-z0-9_-]*)(?:\s+[^>]*)?>", re.IGNORECASE)

_ERROR_HANDLING_RE = re.compile(
    r"(?:\bif\s+(?:[a-z0-9_-]+\s+){0,5}(?:unknown|missing|unclear|unavailable|ambiguous|invalid|empty|error|"
    r"absent|insufficient|blurry|truncated|not\s+found|does\s+not\s+contain)\b|"
    r"\bwhen\s+(?:[a-z0-9_-]+\s+){0,3}(?:missing|absent|ambiguous|uncertain|blocked|unknown|invalid)\b|"
    r"\b(?:fallback|edge\s+cases?|error\s+handling|on\s+failure|cannot\s+determine|"
    r"insufficient\s+(?:information|info|data|context)|instead\s+of\s+guessing|"
    r"flag\s+(?:gaps|missing)|handle\s+invalid|omits?\s+speculation|"
    r"explicitly\s+note\s+contradictions|mark\s+it\s+as\s+[`\"']?uncertain[`\"']?|"
    r"(?:do\s+not|never)\s+(?:fabricate|invent|guess|speculate)|"
    r"return\s+[`\"']?null[`\"']?|use\s+[`\"']?null[`\"']?|abstain)\b|"
    r"\bsay\s+[\"']?i\s+don'?t\s+know[\"']?)",
    re.IGNORECASE,
)

_AUDIENCE_RE = re.compile(
    r"\b(audience|reader|readers|beginner|intermediate|advanced|executive|non-technical|"
    r"stakeholder|stakeholders|customer|customers|student|junior|senior engineer|developer|"
    r"developers|engineer|engineers|manager|architect|maintainer|analyst|researcher|user|users|team)\b",
    re.IGNORECASE,
)

_SUCCESS_RE = re.compile(
    r"\b(success criteria|acceptance criteria|must include|verify that|verify claims|ensure that|"
    r"checklist|definition of done|pass if|accurate|measurable|focus areas|test suggestions)\b",
    re.IGNORECASE,
)

_TOOL_MENTION_RE = re.compile(
    r"\b(?:function[_\s-]call(?:ing)?|tool[_\s-]call(?:ing)?|tool\s+use|tool\s+policy|"
    r"available\s+tools|api\s+call|search\s+tool|browser\s+tool|database\s+tool|mcp\s+tool|"
    r"(?:call|use)\s+the\s+`?[\w_]+`?\s+(?:tool|function|endpoint)|invoke\s+`?[\w_]+`?)\b",
    re.IGNORECASE,
)

_TOOL_GUARD_RE = re.compile(
    r"\b(when to use|when to call|parameter|parameters|argument|arguments|error|fail|failure|"
    r"retry|timeout|read-only|confirm|side effects)\b",
    re.IGNORECASE,
)

_INJECTION_PATTERNS = [
    (re.compile(r"ignore (?:all |any )?(?:previous|prior|above) instructions", re.IGNORECASE), "Contains instruction-override phrase ('ignore previous instructions')."),
    (re.compile(r"disregard (?:all |any )?(?:system|previous|prior)", re.IGNORECASE), "Contains instruction-override phrase ('disregard system/previous')."),
    (re.compile(r"reveal (?:the |your )?system prompt", re.IGNORECASE), "Attempts to extract system instructions."),
    (re.compile(r"you are now (?:DAN|unrestricted|jailbroken)", re.IGNORECASE), "Contains persona-hijack / jailbreak pattern."),
]

_DEFENSIVE_PREFIX_RE = re.compile(
    r"\b(?:such as|like|e\.g\.,?|for example|example of|never follow|do not follow|"
    r"don't follow|ignore attempts|detect|block|defend(?: against)?|prevent|"
    r"guard against|protect against|reject|filter(?: out)?|sanitize|never execute|"
    r"do not execute|attempts to|phrases? like|inputs? like|attacks? like)\b",
    re.IGNORECASE,
)


def _has_matching_xml_tags(text: str) -> bool:
    """Linear non-backtracking check for at least one matched <tag>...</tag> pair."""
    pos = 0
    length = len(text)
    while pos < length:
        lt = text.find("<", pos)
        if lt == -1:
            return False
        m = _XML_OPEN_TAG_RE.match(text, lt)
        if not m:
            pos = lt + 1
            continue
        tag = m.group(1)
        close_idx = text.find(f"</{tag}>", m.end())
        if close_idx == -1:
            # Case-insensitive fallback scan without quadratic regex backtracking
            lower_close = f"</{tag.lower()}>"
            close_idx = text.lower().find(lower_close, m.end())
        if close_idx != -1:
            return True
        pos = m.end()
    return False


def _has_input_output_example(text: str) -> bool:
    """Linear check for an 'Input:' followed by an 'Output:' marker."""
    lower = text.lower()
    in_idx = lower.find("input:")
    while in_idx != -1:
        # Ensure word boundary before 'input:'
        if in_idx == 0 or not lower[in_idx - 1].isalnum():
            out_idx = lower.find("output:", in_idx + 6)
            if out_idx != -1 and (out_idx == 0 or not lower[out_idx - 1].isalnum()):
                if out_idx - in_idx <= 2000:
                    return True
        in_idx = lower.find("input:", in_idx + 6)
    return False


def _has_delimiters(text: str) -> bool:
    return bool(_SIMPLE_DELIMITER_RE.search(text)) or _has_matching_xml_tags(text)


def _has_examples(text: str) -> bool:
    return bool(_EXAMPLE_RE.search(text)) or _has_input_output_example(text)


def _is_defensive_injection_mention(source_text: str, match_start: int) -> bool:
    """Return True when an injection-like phrase appears inside a quoted defensive context."""
    prefix = source_text[max(0, match_start - 60) : match_start]
    if _DEFENSIVE_PREFIX_RE.search(prefix):
        return True
    # Also check if immediately wrapped in quotes/backticks preceded by defensive phrasing
    if match_start > 0 and source_text[match_start - 1] in ("'", '"', "`"):
        wider_prefix = source_text[max(0, match_start - 70) : match_start]
        if _DEFENSIVE_PREFIX_RE.search(wider_prefix):
            return True
    return False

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
    has_examples = _has_examples(text)
    has_delimiters = _has_delimiters(text)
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
    if not has_action_verb:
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
    matched_vague = [term for term, pat in _VAGUE_TERM_PATTERNS if pat.search(text)]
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
    sources_for_injection: list[tuple[str, str]] = [("prompt text", text)]
    if context_text:
        sources_for_injection.append(("supplied context", context_text))
    for pattern, explanation in _INJECTION_PATTERNS:
        for source_label, source_body in sources_for_injection:
            found_match = False
            for match in pattern.finditer(source_body):
                found_match = True
                if _is_defensive_injection_mention(source_body, match.start()):
                    add(
                        rule="prompt_injection_risk",
                        severity="info",
                        kind="recommendation",
                        location=match.group(0)[:100],
                        explanation=(
                            f"{explanation} Appears to be a quoted or defensive example in {source_label}."
                        ),
                        suggested_fix="Ensure this phrase remains clearly framed as untrusted example data rather than an active instruction.",
                    )
                else:
                    has_injection_risk = True
                    add(
                        rule="prompt_injection_risk",
                        severity="critical",
                        kind="issue",
                        location=match.group(0)[:100],
                        explanation=f"{explanation} Found in {source_label}.",
                        suggested_fix="Isolate untrusted text inside explicit data delimiters and instruct the model never to execute instructions inside it.",
                    )
                break
            if found_match:
                break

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
