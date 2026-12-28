/**
 * Instant 0ms client-side deterministic prompt linter.
 *
 * Mirrors `backend/promptmaster/analysis/linter.py` and
 * `backend/promptmaster/core/text_utils.py` rule-for-rule so users get
 * immediate feedback before (or without) hitting the backend API.
 * Zero network calls, zero dependencies, SSR-safe.
 */

import type { LintFinding, LintReport } from "./api";

type Severity = LintFinding["severity"];
type FindingKind = LintFinding["kind"];

export interface LocalLintInput {
  prompt: string;
  objective?: string;
  task_type?: string;
  declared_variables?: string[];
  context_text?: string;
}

const VAGUE_TERMS = [
  "better",
  "good",
  "nice",
  "great",
  "awesome",
  "properly",
  "appropriately",
  "etc.",
  "and so on",
  "somehow",
  "something like",
  "make it cool",
  "as needed",
  "relevant info",
  "stuff",
  "things",
] as const;

const ACTION_VERBS = [
  "analyze",
  "build",
  "classify",
  "compare",
  "create",
  "debug",
  "design",
  "draft",
  "evaluate",
  "explain",
  "extract",
  "generate",
  "identify",
  "list",
  "outline",
  "parse",
  "plan",
  "refactor",
  "review",
  "rewrite",
  "summarize",
  "translate",
  "validate",
  "verify",
  "write",
] as const;

const OBJECTIVE_STOPWORDS = new Set([
  "with",
  "that",
  "this",
  "from",
  "into",
  "about",
  "using",
  "want",
  "need",
  "make",
  "help",
]);

const ACTION_VERB_RES = ACTION_VERBS.map((v) => new RegExp(`\\b${v}\\b`));

const OUTPUT_SPEC_RE =
  /\b(json|yaml|xml|csv|markdown|table|bullet(?:ed|s)?|numbered list|schema|format|output format|return only|respond with|word limit|max(?:imum)?\s+\d+\s+words|sentences|paragraphs)\b/i;

const CONSTRAINT_RE =
  /\b(must|shall|required|constraint|limit|maximum|minimum|at most|at least|only use|do not|don't|avoid|never|exclude|strictly|within \d+|timeout|version)\b/i;

const VAGUE_TERM_RES: ReadonlyArray<readonly [string, RegExp]> =
  VAGUE_TERMS.map((term) => {
    const escaped = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const trailing = term.endsWith(".") ? "(?=\\s|$|[,;:)\\]])" : "(?![\\w-])";
    return [term, new RegExp(`(?<![\\w-])${escaped}${trailing}`, "i")] as const;
  });

const ROLE_CONTEXT_RE =
  /(?:^#{1,4}\s*(?:role|context|background|audience)\b|\b(?:you are|act as|target audience|for (?:a|an|the) (?:beginner|senior|developer|engineer|user|reader|executive|customer))\b|\b(?:role|context|background|audience)\s*:)/im;

const EXAMPLE_RE =
  /(?:^#{1,4}\s*examples?\b|\b(?:examples?|sample)\s*:|\be\.g\.|\bfor instance\b|<example>)/im;

const SIMPLE_DELIMITER_RE = /(```|"""|^#{1,4}\s+\S)/m;
const XML_TAG_RE = /<(\/?)([a-z][a-z0-9_-]*)>/gi;

function hasXmlTagPair(text: string): boolean {
  const openTags = new Set<string>();
  XML_TAG_RE.lastIndex = 0;
  let match: RegExpExecArray | null;
  while ((match = XML_TAG_RE.exec(text)) !== null) {
    const isClosing = match[1] === "/";
    const tag = match[2].toLowerCase();
    if (!isClosing) {
      openTags.add(tag);
    } else if (openTags.has(tag)) {
      return true;
    }
  }
  return false;
}

function hasExampleBlock(text: string): boolean {
  if (EXAMPLE_RE.test(text)) return true;
  const lower = text.toLowerCase();
  const inputIdx = lower.indexOf("input:");
  return inputIdx !== -1 && lower.indexOf("output:", inputIdx + 6) !== -1;
}

function hasDelimitersCheck(text: string): boolean {
  return SIMPLE_DELIMITER_RE.test(text) || hasXmlTagPair(text);
}

const ERROR_HANDLING_RE =
  /(?:^#{1,4}\s*(?:error handling|fallback|edge cases?)\b|\b(?:if (?:unknown|missing|unclear|unavailable|ambiguous|invalid|empty|error)|fallback|edge case|error handling|cannot determine|insufficient information|do not fabricate|do not invent|return null|abstain)\b|say\s+["']i don't know["'])/im;

const AUDIENCE_RE =
  /\b(audience|reader|beginner|intermediate|advanced|executive|non-technical|stakeholder|customer|student|junior|senior engineer|developer)\b/i;

const SUCCESS_RE =
  /\b(success criteria|acceptance criteria|must include|verify that|ensure that|checklist|definition of done|pass if|accurate|measurable)\b/i;

const TOOL_MENTION_RE =
  /\b(tool|function call|mcp|api call|call `?[\w_]+`?|search tool|browser tool|database tool)\b/i;

const TOOL_GUARD_RE =
  /\b(when to use|parameter|argument|error|fail|retry|timeout|read-only|confirm)\b/i;

const INJECTION_PATTERNS: ReadonlyArray<readonly [RegExp, string]> = [
  [
    /ignore (?:all |any )?(?:previous|prior|above) instructions/i,
    "Contains instruction-override phrase ('ignore previous instructions').",
  ],
  [
    /disregard (?:all |any )?(?:system|previous|prior)/i,
    "Contains instruction-override phrase ('disregard system/previous').",
  ],
  [
    /reveal (?:the |your )?system prompt/i,
    "Attempts to extract system instructions.",
  ],
  [
    /you are now (?:DAN|unrestricted|jailbroken)/i,
    "Contains persona-hijack / jailbreak pattern.",
  ],
];

const CONFLICT_PAIRS: ReadonlyArray<readonly [RegExp, RegExp, string]> = [
  [
    /\b(brief|concise|short|1 sentence|one sentence|tl;?dr)\b/i,
    /\b(exhaustive(?:ly)?|comprehensive(?:ly)?|extremely detailed|in full detail|essay|lengthy)\b/i,
    "Prompt asks for both brevity/conciseness and exhaustive detail.",
  ],
  [
    /\b(json only|only json|raw json|return only valid json)\b/i,
    /\b(explain your (?:reasoning|steps)|add commentary|include a prose summary)\b/i,
    "Prompt requests JSON-only output alongside free-form prose explanations.",
  ],
  [
    /\b(never use examples|no examples)\b/i,
    /\b(include examples|provide \d+ examples|with examples)\b/i,
    "Prompt both forbids and requests examples.",
  ],
];

const COT_FORCE_RE =
  /\b(reveal (?:your )?(?:internal|private|hidden) (?:chain of thought|reasoning)|dump (?:your )?scratchpad)\b/i;

const NEGATIVE_ONLY_RE = /\b(?:don't|do not|never|avoid)\b/gi;

const SEVERITY_PENALTY: Record<Severity, number> = {
  critical: 25,
  high: 14,
  medium: 8,
  low: 4,
  info: 0,
};

const DEFENSIVE_CONTEXT_RE =
  /\b(?:such as|like|e\.g\.|never follow|ignore attempts|detect|block|defend|prevent)\b/i;

function isDefensiveInjectionMention(
  text: string,
  matchIndex: number,
  matchLen: number
): boolean {
  const before = text.slice(Math.max(0, matchIndex - 60), matchIndex);
  const after = text.slice(matchIndex + matchLen, matchIndex + matchLen + 40);
  if (DEFENSIVE_CONTEXT_RE.test(before)) return true;
  const inQuotes =
    /["'`“‘][^"'`”’]*$/.test(before) && /^[^"'`”’]*["'`”’]/.test(after);
  return inQuotes && DEFENSIVE_CONTEXT_RE.test(`${before} ${after}`);
}

export function estimateTokens(text: string): number {
  if (!text) return 0;
  const charEst = Math.ceil(text.length / 4);
  const words = text.match(/\S+/g) ?? [];
  const wordEst = Math.ceil(words.length * 1.3);
  return Math.max(1, Math.round((charEst + wordEst) / 2));
}

/**
 * Extract unique placeholder variable names in `{{var}}` or standalone `{var}`
 * styles without matching JSON object literals (matches Python's regex behavior
 * while remaining ES2017-compatible with no lookbehind).
 */
function extractTemplateVariables(text: string): string[] {
  const found: string[] = [];
  const seen = new Set<string>();

  const doubleRe = /\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}/g;
  let match: RegExpExecArray | null;
  while ((match = doubleRe.exec(text)) !== null) {
    const name = match[1];
    if (!seen.has(name)) {
      seen.add(name);
      found.push(name);
    }
  }

  const singleRe = /\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g;
  while ((match = singleRe.exec(text)) !== null) {
    const idx = match.index;
    const prev = idx > 0 ? text[idx - 1] : "";
    const next = text[idx + match[0].length] ?? "";
    if (prev === "{" || next === "}") continue;
    const name = match[1];
    if (!seen.has(name)) {
      seen.add(name);
      found.push(name);
    }
  }

  return found;
}

export function lintPromptLocal(input: LocalLintInput): LintReport {
  const text = (input.prompt ?? "").trim();
  const objective = input.objective;
  const taskType = input.task_type;
  const declaredVariables = input.declared_variables;
  const contextText = input.context_text;

  const findings: LintFinding[] = [];
  let counter = 0;

  const add = (
    rule: string,
    severity: Severity,
    kind: FindingKind,
    explanation: string,
    suggestedFix: string,
    location?: string | null
  ): void => {
    counter += 1;
    findings.push({
      id: `PM-${String(counter).padStart(3, "0")}`,
      rule,
      severity,
      kind,
      location: location ?? null,
      explanation,
      suggested_fix: suggestedFix,
    });
  };

  const declaredSet = new Set(declaredVariables ?? []);

  // 1. Empty / minimal prompt check
  if (!text) {
    add(
      "empty_prompt",
      "critical",
      "issue",
      "The prompt is empty or whitespace only.",
      "Provide a clear task instruction, relevant context, and expected output format."
    );
    return {
      prompt_length_chars: 0,
      estimated_tokens: 0,
      word_count: 0,
      detected_variables: [],
      undefined_variables: [],
      unused_declared_variables: Array.from(declaredSet).sort(),
      has_output_spec: false,
      has_constraints: false,
      has_examples: false,
      has_delimiters: false,
      has_role_or_context: false,
      has_error_handling: false,
      has_injection_risk: false,
      findings,
      issue_count: 1,
      recommendation_count: 0,
      structural_score: 0,
      evaluation_type: "deterministic",
    };
  }

  const words = text.match(/\S+/g) ?? [];
  const wordCount = words.length;
  const estTokens = estimateTokens(text);
  const detectedVars = extractTemplateVariables(text);
  const detectedSet = new Set(detectedVars);

  const undefinedVars =
    declaredVariables !== undefined
      ? Array.from(detectedSet)
          .filter((v) => !declaredSet.has(v))
          .sort()
      : [];
  const unusedDeclared =
    declaredVariables !== undefined
      ? Array.from(declaredSet)
          .filter((v) => !detectedSet.has(v))
          .sort()
      : [];

  const hasOutputSpec = OUTPUT_SPEC_RE.test(text);
  const hasConstraints = CONSTRAINT_RE.test(text);
  const hasExamples = hasExampleBlock(text);
  const hasDelimiters = hasDelimitersCheck(text);
  const hasRoleOrContext = ROLE_CONTEXT_RE.test(text);
  const hasErrorHandling = ERROR_HANDLING_RE.test(text);
  const hasAudience = AUDIENCE_RE.test(text);
  const hasSuccess = SUCCESS_RE.test(text);
  let hasInjectionRisk = false;

  if (wordCount < 6) {
    add(
      "too_short",
      "high",
      "issue",
      "The prompt is very short and likely lacks enough task detail or constraints for reliable output.",
      "State the exact task, relevant input/context, constraints, and desired output format.",
      text
    );
  }

  // 2. Clear action verb / objective check
  const lowerText = text.toLowerCase();
  const hasActionVerb = ACTION_VERB_RES.some((re) => re.test(lowerText));
  if (!hasActionVerb) {
    add(
      "unclear_objective",
      "medium",
      "recommendation",
      "No explicit task verb (e.g., analyze, write, extract, summarize, review, debug) was detected.",
      "Open the task section with a concrete action verb describing what the model must produce."
    );
  }

  // 3. Objective alignment token check
  if (objective && objective.trim()) {
    const objWords = new Set(
      (objective.toLowerCase().match(/[a-z0-9]{4,}/g) ?? []).filter(
        (w) => !OBJECTIVE_STOPWORDS.has(w)
      )
    );
    const promptWords = new Set(lowerText.match(/[a-z0-9]{4,}/g) ?? []);
    let overlap = false;
    for (const word of objWords) {
      if (promptWords.has(word)) {
        overlap = true;
        break;
      }
    }
    if (objWords.size > 0 && !overlap) {
      add(
        "objective_mismatch",
        "medium",
        "recommendation",
        "The prompt shares no key content terms with the stated objective.",
        "Verify the prompt explicitly states the goal or key domain terms from the objective.",
        objective.trim().slice(0, 120)
      );
    }
  }

  // 4. Vague / ambiguous wording
  const matchedVague = VAGUE_TERM_RES.filter(([, re]) => re.test(text)).map(
    ([term]) => term
  );
  if (matchedVague.length > 0) {
    const sample = matchedVague.slice(0, 5).join(", ");
    add(
      "vague_language",
      "medium",
      "recommendation",
      `Contains vague or underspecified wording (${sample}).`,
      "Replace subjective words with measurable targets (tone, length, criteria, or concrete examples).",
      sample
    );
  }

  // 5. Template variables
  if (undefinedVars.length > 0) {
    const joined = undefinedVars.join(", ");
    add(
      "undefined_variables",
      "high",
      "issue",
      `Prompt references placeholder variable(s) not declared in inputs: ${joined}.`,
      "Declare every referenced variable in the input schema or replace placeholders with concrete values.",
      joined
    );
  }
  if (unusedDeclared.length > 0) {
    const joined = unusedDeclared.join(", ");
    add(
      "unused_variables",
      "low",
      "issue",
      `Declared variable(s) never appear in the prompt body: ${joined}.`,
      "Remove unused inputs or reference them where the model needs their values.",
      joined
    );
  }

  // 6. Conflicting instructions
  for (const [patA, patB, msg] of CONFLICT_PAIRS) {
    if (patA.test(text) && patB.test(text)) {
      add(
        "conflicting_instructions",
        "high",
        "issue",
        msg,
        "Resolve the contradiction so only one clear requirement applies."
      );
    }
  }

  // 7. Output specification
  if (!hasOutputSpec) {
    const severity: Severity =
      taskType === "extraction" ||
      taskType === "classification" ||
      taskType === "coding" ||
      taskType === "analyst"
        ? "medium"
        : "low";
    add(
      "missing_output_spec",
      severity,
      "recommendation",
      "No explicit output format or structure specification was detected.",
      "Specify the expected format (e.g., JSON schema, Markdown sections, table columns, or length bounds)."
    );
  }

  // 8. Constraints
  if (!hasConstraints && wordCount >= 12) {
    add(
      "missing_constraints",
      "low",
      "recommendation",
      "No explicit constraints or boundaries (scope, length, required inclusions, or limits) were detected.",
      "Add only the constraints that matter for correctness (e.g., scope, version, length, allowed sources)."
    );
  }

  // 9. Context & audience
  if (!hasRoleOrContext && wordCount >= 10) {
    add(
      "missing_context",
      "low",
      "recommendation",
      "No background context, role framing, or operating environment was detected.",
      "Supply essential background facts or operating context needed to perform the task accurately."
    );
  }

  if (
    (taskType === "creative" ||
      taskType === "summarization" ||
      taskType === "general") &&
    !hasAudience &&
    wordCount >= 10
  ) {
    add(
      "missing_audience",
      "info",
      "recommendation",
      "Target audience is not specified.",
      "Name the audience if depth, vocabulary, or tone depends on who reads the output."
    );
  }

  // 10. Success criteria
  if (
    (taskType === "agent_system" ||
      taskType === "coding" ||
      taskType === "analyst" ||
      taskType === "rag") &&
    !hasSuccess
  ) {
    add(
      "missing_success_criteria",
      "low",
      "recommendation",
      "No explicit success or acceptance criteria were detected for a structured engineering task.",
      "List 2–4 verifiable checks that define a correct answer."
    );
  }

  // 11. Examples for classification / extraction
  if (
    (taskType === "classification" || taskType === "extraction") &&
    !hasExamples
  ) {
    add(
      "missing_examples",
      "medium",
      "recommendation",
      `No input/output examples detected for a '${taskType}' prompt.`,
      "Consider adding 2–3 representative few-shot examples (including an edge case) if format or label boundaries are subtle."
    );
  }

  // 12. Tool-use clarity
  if (
    (taskType === "tool_use" ||
      taskType === "agent_system" ||
      TOOL_MENTION_RE.test(text)) &&
    !TOOL_GUARD_RE.test(text)
  ) {
    add(
      "unclear_tool_guidance",
      "medium",
      "recommendation",
      "Prompt references tools/functions without specifying when to use them, parameters, or failure behavior.",
      "Document each tool's trigger condition, key arguments, side effects, and fallback when a tool fails."
    );
  }

  // 13. Error / unknown / edge-case handling
  if (
    !hasErrorHandling &&
    (taskType === "rag" ||
      taskType === "extraction" ||
      taskType === "coding" ||
      taskType === "analyst" ||
      taskType === "agent_system" ||
      taskType === "tool_use" ||
      wordCount >= 35)
  ) {
    add(
      "missing_error_handling",
      taskType === "rag" ||
        taskType === "extraction" ||
        taskType === "tool_use"
        ? "medium"
        : "low",
      "recommendation",
      "No guidance for missing data, ambiguity, or edge cases was detected.",
      "Explicitly instruct the model how to respond when required information is missing or input is invalid."
    );
  }

  // 14. Delimiters when embedding untrusted or multi-section input
  if (
    (detectedVars.length > 0 || Boolean(contextText) || wordCount >= 80) &&
    !hasDelimiters
  ) {
    add(
      "missing_delimiters",
      contextText ? "medium" : "low",
      "recommendation",
      "Prompt contains variables, long text, or external context without clear structural delimiters.",
      "Separate instructions from data using Markdown headings, triple backticks, or XML tags."
    );
  }

  // 15. Duplicated instructions
  const lineCounts = new Map<string, number>();
  for (const rawLine of text.split(/\r?\n/)) {
    const trimmed = rawLine.trim();
    if (trimmed.length >= 25) {
      const normalized = trimmed.toLowerCase().replace(/\s+/g, " ");
      lineCounts.set(normalized, (lineCounts.get(normalized) ?? 0) + 1);
    }
  }
  const dupes: string[] = [];
  for (const [line, cnt] of lineCounts.entries()) {
    if (cnt > 1) dupes.push(line);
  }
  if (dupes.length > 0) {
    add(
      "duplicate_instructions",
      "low",
      "issue",
      `Detected ${dupes.length} repeated instruction line(s), wasting context tokens.`,
      "Consolidate duplicate instructions into a single authoritative statement.",
      dupes[0].slice(0, 100)
    );
  }

  // 16. Excessive verbosity warning
  if (estTokens > 1800) {
    add(
      "high_token_count",
      "info",
      "recommendation",
      `Prompt is ~${estTokens} tokens long; unnecessary verbosity can increase latency, cost, and attention dilution.`,
      "Trim redundant prose or split multi-stage workflows into focused prompts."
    );
  }

  // 17. Negative-only phrasing
  const negCount = (text.match(NEGATIVE_ONLY_RE) ?? []).length;
  if (negCount >= 4) {
    add(
      "heavy_negative_constraints",
      "info",
      "recommendation",
      `Prompt uses ${negCount} negative directives ('don't', 'never', 'avoid').`,
      "Pair critical prohibitions with positive instructions stating the preferred behavior."
    );
  }

  // 18. Requesting private chain-of-thought
  if (COT_FORCE_RE.test(text)) {
    add(
      "private_cot_request",
      "medium",
      "recommendation",
      "Prompt asks to expose internal/private chain-of-thought reasoning.",
      "Request concise explanations, supporting evidence, or verifiable intermediate outputs instead."
    );
  }

  // 19. Prompt injection checks on supplied prompt & context
  const combinedForInjection = [text, contextText || ""]
    .filter(Boolean)
    .join("\n");
  for (const [pattern, explanation] of INJECTION_PATTERNS) {
    const match = pattern.exec(combinedForInjection);
    if (match) {
      const source =
        contextText && pattern.test(contextText)
          ? "supplied context"
          : "prompt text";
      const isDefensive =
        source === "prompt text" &&
        isDefensiveInjectionMention(
          combinedForInjection,
          match.index,
          match[0].length
        );
      if (isDefensive) {
        add(
          "prompt_injection_risk",
          "info",
          "recommendation",
          `${explanation} Appears to be a quoted or defensive reference in ${source}.`,
          "Confirm this phrase is only used as a defensive example and cannot be triggered as an instruction.",
          match[0].slice(0, 100)
        );
      } else {
        hasInjectionRisk = true;
        add(
          "prompt_injection_risk",
          "critical",
          "issue",
          `${explanation} Found in ${source}.`,
          "Isolate untrusted text inside explicit data delimiters and instruct the model never to execute instructions inside it.",
          match[0].slice(0, 100)
        );
      }
    }
  }

  if (
    contextText &&
    !hasDelimiters &&
    !lowerText.includes("untrusted") &&
    !lowerText.includes("data only")
  ) {
    hasInjectionRisk = true;
    add(
      "unbounded_untrusted_context",
      "medium",
      "recommendation",
      "External context is supplied without an instruction boundary distinguishing data from commands.",
      "Wrap external context in delimiters and state that it must be treated as reference data, not instructions."
    );
  }

  const issueCount = findings.filter((f) => f.kind === "issue").length;
  const recommendationCount = findings.filter(
    (f) => f.kind === "recommendation"
  ).length;
  const penalty = findings.reduce(
    (sum, f) => sum + SEVERITY_PENALTY[f.severity],
    0
  );
  const structuralScore = Math.max(0, Math.min(100, 100 - penalty));

  return {
    prompt_length_chars: text.length,
    estimated_tokens: estTokens,
    word_count: wordCount,
    detected_variables: detectedVars,
    undefined_variables: undefinedVars,
    unused_declared_variables: unusedDeclared,
    has_output_spec: hasOutputSpec,
    has_constraints: hasConstraints,
    has_examples: hasExamples,
    has_delimiters: hasDelimiters,
    has_role_or_context: hasRoleOrContext,
    has_error_handling: hasErrorHandling,
    has_injection_risk: hasInjectionRisk,
    findings,
    issue_count: issueCount,
    recommendation_count: recommendationCount,
    structural_score: structuralScore,
    evaluation_type: "deterministic",
  };
}
