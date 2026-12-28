"use client";

import { useEffect, useRef, useState } from "react";
import {
  Scale,
  Loader2,
  AlertCircle,
  RotateCcw,
  Award,
  Share2,
  Download,
} from "lucide-react";
import { Header } from "@/components/header";
import { Footer } from "@/components/footer";
import { api, type ComparisonReport, type TestCase } from "@/lib/api";
import {
  consumeHandoff,
  decodeShareState,
  encodeShareState,
} from "@/lib/workspace-handoff";
import { downloadTextFile } from "@/lib/export-utils";
import { toast } from "sonner";
import { cn } from "@/lib/utils";

const VALID_RUBRICS = new Set([
  "general",
  "coding",
  "creative",
  "analyst",
  "agent_system",
  "tool_use",
  "rag",
]);

function formatCompareError(err: unknown, fallback: string): string {
  if (err && typeof err === "object" && "retryAfterSeconds" in err) {
    const secs = (err as { retryAfterSeconds?: unknown }).retryAfterSeconds;
    if (typeof secs === "number" && Number.isFinite(secs) && secs >= 0) {
      return secs > 0
        ? `Rate limit reached. Try again in ${Math.ceil(secs)}s.`
        : "Rate limit reached. Please try again in a moment.";
    }
  }
  return err instanceof Error ? err.message : fallback;
}

function formatComparisonMarkdown(
  report: ComparisonReport,
  promptA: string,
  promptB: string
): string {
  const lines: string[] = [
    "# Prompt Master Comparison Report",
    "",
    `- **Objective:** ${report.objective}`,
    `- **Rubric:** ${report.rubric_id} v${report.rubric_version}`,
    `- **Mode:** ${report.comparison_mode}`,
  ];
  if (report.recommended_label) {
    lines.push(`- **Winner:** ${report.recommended_label}`);
  }
  lines.push("", "## Recommendation", "", report.recommendation_reason, "");
  lines.push("## Candidates", "");
  for (const c of report.candidates) {
    lines.push(`### ${c.label}`);
    lines.push("");
    lines.push(`- **Structural score:** ${c.structural_score}/100`);
    if (typeof c.model_score === "number") {
      lines.push(`- **Model score:** ${c.model_score}/100`);
    }
    lines.push(`- **Issues:** ${c.issue_count}`);
    lines.push(`- **Recommendations:** ${c.recommendation_count}`);
    lines.push(`- **Estimated tokens:** ${c.estimated_tokens}`);
    if (typeof c.pass_rate === "number") {
      lines.push(`- **Pass rate:** ${(c.pass_rate * 100).toFixed(1)}%`);
    }
    if (c.strengths.length > 0) {
      lines.push(`- **Strengths:** ${c.strengths.join(", ")}`);
    }
    if (c.weaknesses.length > 0) {
      lines.push(`- **Weaknesses:** ${c.weaknesses.join("; ")}`);
    }
    lines.push("");
  }
  lines.push("## Prompt Texts", "", "### Candidate A", "", "```text", promptA, "```", "");
  lines.push("### Candidate B", "", "```text", promptB, "```", "");
  if (report.limitations.length > 0) {
    lines.push("## Limitations", "");
    for (const lim of report.limitations) {
      lines.push(`- ${lim}`);
    }
    lines.push("");
  }
  return lines.join("\n");
}

const SAMPLE_COMPARE = {
  objective: "Classify customer support messages into JSON triage output",
  promptA: "Read this message and tell me what category it is in JSON.",
  promptB: `## Role
Support triage classifier.

## Task
Classify the message in {{text}} into one category: billing, technical, account, or other.

## Constraints
- Return valid JSON only with no extra prose.
- Do not infer details not present in {{text}}.

## Output Format
{"category": "billing|technical|account|other", "confidence": "low|medium|high"}

## Error Handling
If {{text}} is empty or ambiguous, use "other" and set confidence to "low".`,
  testCases: JSON.stringify(
    [
      {
        id: "billing-1",
        input_variables: { text: "My card was charged twice for March." },
        expected_json: true,
        expected_contains: ["billing"],
      },
    ],
    null,
    2
  ),
};

export default function ComparePage() {
  const [objective, setObjective] = useState("");
  const [rubricId, setRubricId] = useState("general");
  const [promptA, setPromptA] = useState("");
  const [promptB, setPromptB] = useState("");
  const [testCasesJson, setTestCasesJson] = useState("");
  const [useModelEval, setUseModelEval] = useState(false);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [errorField, setErrorField] = useState<"fields" | "tests" | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [report, setReport] = useState<ComparisonReport | null>(null);
  const reqIdRef = useRef(0);
  const abortControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      const fromHash = decodeShareState(window.location.hash);
      const source = fromHash ?? consumeHandoff("compare");
      if (!source) return;
      if (source.objective) setObjective(source.objective);
      if (source.rubricId && VALID_RUBRICS.has(source.rubricId)) {
        setRubricId(source.rubricId);
      }
      const nextA = source.candidateA ?? source.prompt;
      if (nextA) setPromptA(nextA);
      if (source.candidateB) setPromptB(source.candidateB);
      if (fromHash) {
        toast.info("Loaded shared comparison from link.");
      } else {
        toast.info("Loaded candidates into Compare.");
      }
    });
    return () => {
      active = false;
      reqIdRef.current += 1;
      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
    };
  }, []);

  const handleShare = async () => {
    if (!objective.trim() && !promptA.trim() && !promptB.trim()) {
      toast.error("Add a prompt or objective before sharing.");
      return;
    }
    const hash = encodeShareState({
      objective: objective.trim() || undefined,
      rubricId,
      candidateA: promptA || undefined,
      candidateB: promptB || undefined,
      source: "compare",
    });
    if (!hash) {
      toast.error("This comparison is too large for a shareable link.");
      return;
    }
    const shareUrl = `${window.location.origin}${window.location.pathname}${window.location.search}${hash}`;
    try {
      window.history.replaceState(null, "", hash);
    } catch {
      // ignore history update failure
    }
    try {
      await navigator.clipboard.writeText(shareUrl);
      toast.success("Share link copied!");
    } catch {
      toast.error("Could not copy share link. Copy it from the address bar.");
    }
  };

  const handleExportJson = () => {
    if (!report) return;
    const payload = JSON.stringify(
      {
        exported_at: new Date().toISOString(),
        candidate_a: promptA,
        candidate_b: promptB,
        report,
      },
      null,
      2
    );
    const ok = downloadTextFile(
      "prompt-comparison.json",
      `${payload}\n`,
      "application/json;charset=utf-8"
    );
    if (ok) toast.success("JSON report downloaded.");
  };

  const handleExportMd = () => {
    if (!report) return;
    const md = formatComparisonMarkdown(report, promptA, promptB);
    const ok = downloadTextFile(
      "prompt-comparison.md",
      md,
      "text/markdown;charset=utf-8"
    );
    if (ok) toast.success("Markdown report downloaded.");
  };

  const loadExample = () => {
    setObjective(SAMPLE_COMPARE.objective);
    setPromptA(SAMPLE_COMPARE.promptA);
    setPromptB(SAMPLE_COMPARE.promptB);
    setTestCasesJson("");
    setFieldError(null);
    setErrorField(null);
  };

  const resetAll = () => {
    reqIdRef.current += 1;
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setIsRunning(false);
    setObjective("");
    setPromptA("");
    setPromptB("");
    setTestCasesJson("");
    setUseModelEval(false);
    setFieldError(null);
    setErrorField(null);
    setReport(null);
    if (typeof window !== "undefined" && window.location.hash) {
      try {
        window.history.replaceState(
          null,
          "",
          window.location.pathname + window.location.search
        );
      } catch {
        // ignore history update failure
      }
    }
  };

  const handleCompare = async () => {
    if (!objective.trim() || !promptA.trim() || !promptB.trim()) {
      setFieldError(
        "Please provide a shared objective along with both Candidate A and Candidate B."
      );
      setErrorField("fields");
      return;
    }

    let parsedCases: TestCase[] | undefined;
    if (testCasesJson.trim()) {
      try {
        const raw = JSON.parse(testCasesJson);
        if (!Array.isArray(raw)) {
          throw new Error(
            "Test cases must be a JSON array of objects, for example [{ \"id\": \"case-1\", ... }]."
          );
        }
        parsedCases = raw as TestCase[];
      } catch (err) {
        setFieldError(
          err instanceof Error
            ? err.message
            : "We couldn't parse that JSON. Check for missing commas or quotes."
        );
        setErrorField("tests");
        document.getElementById("c-tests")?.focus();
        return;
      }
    }

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    const reqId = ++reqIdRef.current;

    setFieldError(null);
    setErrorField(null);
    setIsRunning(true);
    try {
      const res = await api.comparePrompts(
        {
          objective: objective.trim(),
          rubric_id: rubricId,
          use_model_eval: useModelEval,
          candidates: [
            { label: "Candidate A", prompt: promptA },
            { label: "Candidate B", prompt: promptB },
          ],
          test_cases: parsedCases,
        },
        controller.signal
      );
      if (reqId !== reqIdRef.current) return;
      setReport(res);
    } catch (err) {
      if (reqId !== reqIdRef.current) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
      toast.error(formatCompareError(err, "Comparison failed."));
    } finally {
      if (reqId === reqIdRef.current) {
        setIsRunning(false);
      }
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
    }
  };

  return (
    <div className="min-h-[100svh] flex flex-col bg-[#ffffff] text-[#000000]">
      <Header />

      <main className="flex-1">
        {/* Band 1: Paper White Header */}
        <section className="bg-[#ffffff] border-b border-black">
          <div className="page-container py-10 sm:py-14 flex flex-col lg:flex-row lg:items-end justify-between gap-6">
            <div className="space-y-4 max-w-2xl">
              <span className="slush-badge inline-flex items-center gap-2 bg-[#e9ccff] text-[#000000] border border-black rounded-full px-3.5 py-1 text-xs font-bold uppercase tracking-[0.032em]">
                <span
                  className="h-2.5 w-2.5 rounded-full bg-[#5c4ade] border border-black"
                  aria-hidden="true"
                />
                Side-by-side prompt evaluation
              </span>
              <h1 className="slush-display text-[#000000]">COMPARE &amp; TEST</h1>
              <p className="text-base sm:text-lg text-[#000000] leading-relaxed max-w-xl">
                Score Candidate A against Candidate B structurally with zero API
                keys, or attach JSON test cases to run real executions against
                your configured provider.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3 shrink-0">
              <button
                type="button"
                onClick={handleShare}
                className="slush-ghost min-h-[44px] px-5 rounded-full bg-[#ffffff] text-[#000000] border border-black text-sm font-medium inline-flex items-center justify-center gap-2 hover:bg-[#e9e9e9] transition-colors cursor-pointer"
              >
                <Share2 className="h-4 w-4" aria-hidden="true" />
                Share
              </button>
              <button
                type="button"
                onClick={loadExample}
                className="slush-ghost min-h-[44px] px-5 rounded-full bg-[#ffffff] text-[#000000] border border-black text-sm font-medium inline-flex items-center justify-center hover:bg-[#e9e9e9] transition-colors cursor-pointer"
              >
                Load example
              </button>
              <button
                type="button"
                onClick={resetAll}
                className="slush-ghost min-h-[44px] px-5 rounded-full bg-[#ffffff] text-[#000000] border border-black text-sm font-medium inline-flex items-center justify-center gap-2 hover:bg-[#e9e9e9] transition-colors cursor-pointer"
                aria-label="Reset comparison"
              >
                <RotateCcw className="h-4 w-4" aria-hidden="true" />
                Reset
              </button>
            </div>
          </div>
        </section>

        {/* Band 2: Sky Wash Inputs Panel */}
        <section className="bg-[#dceeff] border-b border-black">
          <div className="page-container py-10 sm:py-12">
            <div className="slush-card-lg bg-[#ffffff] border border-black rounded-[28px] p-5 sm:p-8 space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="md:col-span-2 space-y-1.5">
                  <label
                    htmlFor="c-obj"
                    className="block text-sm font-semibold text-[#000000]"
                  >
                    Shared objective <span aria-hidden="true">*</span>
                  </label>
                  <input
                    id="c-obj"
                    type="text"
                    required
                    value={objective}
                    onChange={(e) => {
                      setObjective(e.target.value);
                      if (fieldError) {
                        setFieldError(null);
                        setErrorField(null);
                      }
                    }}
                    placeholder="Classify incoming support messages into JSON"
                    aria-invalid={Boolean(
                      fieldError && errorField === "fields" && !objective.trim()
                    )}
                    aria-describedby={
                      fieldError && errorField === "fields"
                        ? "c-form-error"
                        : undefined
                    }
                    className="slush-field w-full min-h-[44px] px-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555]"
                  />
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="c-rubric"
                    className="block text-sm font-semibold text-[#000000]"
                  >
                    Rubric
                  </label>
                  <select
                    id="c-rubric"
                    value={rubricId}
                    onChange={(e) => setRubricId(e.target.value)}
                    className="slush-field w-full min-h-[44px] px-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000]"
                  >
                    <option value="general">General</option>
                    <option value="coding">Coding</option>
                    <option value="creative">Creative</option>
                    <option value="analyst">Analyst</option>
                    <option value="agent_system">Agent System</option>
                    <option value="tool_use">Tool Use</option>
                    <option value="rag">RAG Grounded</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <div className="space-y-1.5">
                  <label
                    htmlFor="c-a"
                    className="inline-flex items-center gap-2 text-sm font-semibold text-[#000000]"
                  >
                    <span
                      className="h-3 w-3 rounded-full bg-[#e9ccff] border border-black"
                      aria-hidden="true"
                    />
                    Candidate A <span aria-hidden="true">*</span>
                  </label>
                  <textarea
                    id="c-a"
                    required
                    value={promptA}
                    onChange={(e) => {
                      setPromptA(e.target.value);
                      if (fieldError) {
                        setFieldError(null);
                        setErrorField(null);
                      }
                    }}
                    placeholder="Paste Candidate A prompt..."
                    aria-invalid={Boolean(
                      fieldError && errorField === "fields" && !promptA.trim()
                    )}
                    aria-describedby={
                      fieldError && errorField === "fields"
                        ? "c-form-error"
                        : undefined
                    }
                    className="slush-field w-full min-h-[200px] p-4 rounded-[20px] border border-black bg-[#ffffff] text-base font-mono leading-relaxed text-[#000000] placeholder:text-[#555555] resize-y"
                  />
                </div>
                <div className="space-y-1.5">
                  <label
                    htmlFor="c-b"
                    className="inline-flex items-center gap-2 text-sm font-semibold text-[#000000]"
                  >
                    <span
                      className="h-3 w-3 rounded-full bg-[#dceeff] border border-black"
                      aria-hidden="true"
                    />
                    Candidate B <span aria-hidden="true">*</span>
                  </label>
                  <textarea
                    id="c-b"
                    required
                    value={promptB}
                    onChange={(e) => {
                      setPromptB(e.target.value);
                      if (fieldError) {
                        setFieldError(null);
                        setErrorField(null);
                      }
                    }}
                    placeholder="Paste Candidate B prompt..."
                    aria-invalid={Boolean(
                      fieldError && errorField === "fields" && !promptB.trim()
                    )}
                    aria-describedby={
                      fieldError && errorField === "fields"
                        ? "c-form-error"
                        : undefined
                    }
                    className="slush-field w-full min-h-[200px] p-4 rounded-[20px] border border-black bg-[#ffffff] text-base font-mono leading-relaxed text-[#000000] placeholder:text-[#555555] resize-y"
                  />
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label
                    htmlFor="c-tests"
                    className="text-sm font-semibold text-[#000000]"
                  >
                    Test cases JSON{" "}
                    <span className="font-normal text-[#333333]">
                      (optional — requires configured LLM provider)
                    </span>
                  </label>
                  {!testCasesJson && (
                    <button
                      type="button"
                      onClick={() => setTestCasesJson(SAMPLE_COMPARE.testCases)}
                      className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold hover:bg-[#e9e9e9] cursor-pointer"
                    >
                      Insert sample test
                    </button>
                  )}
                </div>
                <textarea
                  id="c-tests"
                  value={testCasesJson}
                  onChange={(e) => {
                    setTestCasesJson(e.target.value);
                    if (fieldError) {
                      setFieldError(null);
                      setErrorField(null);
                    }
                  }}
                  placeholder='[{"id": "case-1", "input_variables": {"text": "My card was charged twice"}, "expected_json": true, "expected_contains": ["billing"]}]'
                  aria-invalid={Boolean(fieldError && errorField === "tests")}
                  aria-describedby={
                    fieldError && errorField === "tests"
                      ? "c-form-error"
                      : undefined
                  }
                  className={cn(
                    "slush-field w-full min-h-[104px] p-4 rounded-[20px] border bg-[#ffffff] text-base font-mono text-[#000000] placeholder:text-[#555555] resize-y",
                    fieldError && errorField === "tests"
                      ? "border-[#fb4903] bg-[#fff5f2]"
                      : "border-black"
                  )}
                />
              </div>

              {fieldError && (
                <p
                  id="c-form-error"
                  role="alert"
                  className="text-sm font-medium text-[#000000] bg-[#fb4903] border border-black rounded-[16px] px-4 py-3 flex items-start gap-2.5"
                >
                  <AlertCircle
                    className="h-4 w-4 shrink-0 mt-0.5"
                    aria-hidden="true"
                  />
                  <span>{fieldError}</span>
                </p>
              )}

              <div className="pt-2 border-t border-black space-y-4">
                <label className="inline-flex items-center gap-2.5 text-sm font-semibold text-[#000000] cursor-pointer select-none min-h-[44px]">
                  <input
                    id="c-use-model-eval"
                    type="checkbox"
                    checked={useModelEval}
                    onChange={(e) => setUseModelEval(e.target.checked)}
                    className="h-4 w-4 accent-black border border-black rounded cursor-pointer"
                  />
                  <span>
                    Include LLM-assisted rubric evaluation{" "}
                    <span className="font-normal text-[#333333]">
                      (requires configured provider)
                    </span>
                  </span>
                </label>

                <div className="flex flex-wrap items-center gap-4">
                  <button
                    type="button"
                    disabled={isRunning}
                    onClick={handleCompare}
                    className="slush-cta min-h-[44px] px-6 rounded-full bg-[#000000] text-[#ffffff] border border-black text-sm font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-55 cursor-pointer"
                  >
                    {isRunning ? (
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <Scale className="h-4 w-4" aria-hidden="true" />
                    )}
                    {testCasesJson.trim()
                      ? "Compare + run tests"
                      : useModelEval
                      ? "Compare + model eval"
                      : "Compare structurally (no LLM)"}
                  </button>
                  <span className="text-sm text-[#000000]">
                    Structural checks never claim unmeasured runtime gains.
                  </span>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Band 3: Paper White Results */}
        {(isRunning || report) && (
          <section className="bg-[#ffffff]">
            <div className="page-container py-10 sm:py-12 space-y-6">
              {isRunning ? (
                <div
                  className="slush-card-lg bg-[#ffffff] border border-black rounded-[28px] p-6 sm:p-8 space-y-5"
                  aria-live="polite"
                  aria-busy="true"
                >
                  <p className="text-sm font-semibold text-[#000000]">
                    {testCasesJson.trim()
                      ? "Scoring candidates and running test cases..."
                      : "Comparing prompt structure..."}
                  </p>
                  <div className="slush-skeleton h-7 w-56 rounded-full bg-[#e9e9e9]" />
                  <div className="slush-skeleton h-4 w-full rounded-full bg-[#e9e9e9]" />
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-5 pt-2">
                    <div className="slush-skeleton h-48 w-full rounded-[24px] bg-[#e9e9e9]" />
                    <div className="slush-skeleton h-48 w-full rounded-[24px] bg-[#e9e9e9]" />
                  </div>
                </div>
              ) : report ? (
                <>
                  {/* Summary & Honest Limitations */}
                  <div className="slush-card bg-[#ffffff] border border-black rounded-[24px] p-5 sm:p-6 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#e9e9e9] text-[#000000] text-xs font-mono font-bold">
                          mode: {report.comparison_mode}
                        </span>
                        <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#ffffff] text-[#000000] text-xs font-mono font-bold">
                          rubric: {report.rubric_id} v{report.rubric_version}
                        </span>
                        {report.recommended_label && (
                          <span className="slush-badge inline-flex items-center gap-1.5 px-3 py-0.5 rounded-full border border-black bg-[#ffd731] text-[#000000] text-xs font-bold">
                            <Award className="h-3.5 w-3.5" aria-hidden="true" />
                            Winner: {report.recommended_label}
                          </span>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={handleExportMd}
                          className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                        >
                          <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Download .md</span>
                        </button>
                        <button
                          type="button"
                          onClick={handleExportJson}
                          className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                        >
                          <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Download .json</span>
                        </button>
                      </div>
                    </div>

                    <p className="text-base text-[#000000] leading-relaxed">
                      {report.recommendation_reason}
                    </p>

                    {report.limitations.length > 0 && (
                      <div className="space-y-2 pt-1">
                        {report.limitations.map((lim, i) => (
                          <div
                            key={i}
                            className="flex items-start gap-2.5 text-sm text-[#000000] bg-[#e9e9e9] border border-black rounded-[16px] px-4 py-3"
                          >
                            <span className="h-6 w-6 rounded-full border border-black bg-[#fb4903] text-[#000000] inline-flex items-center justify-center shrink-0">
                              <AlertCircle
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                            </span>
                            <span>{lim}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Side-by-side Candidate Cards (symmetric winner treatment) */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    {report.candidates.map((c) => {
                      const isWinner = report.recommended_label === c.label;
                      const cardBg = isWinner ? "bg-[#e9ccff]" : "bg-[#ffffff]";

                      return (
                        <article
                          key={c.label}
                          className={cn(
                            "slush-card border border-black rounded-[28px] p-6 sm:p-7 space-y-5",
                            cardBg
                          )}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-black">
                            <div className="flex flex-wrap items-center gap-2">
                              <h2 className="text-xl font-bold tracking-tight text-[#000000]">
                                {c.label}
                              </h2>
                              {isWinner && (
                                <span className="slush-badge inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full border border-black bg-[#ffd731] text-[#000000] text-xs font-bold">
                                  <Award
                                    className="h-3 w-3"
                                    aria-hidden="true"
                                  />
                                  Winner
                                </span>
                              )}
                            </div>
                            <span
                              className={cn(
                                "slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black text-[#000000] text-sm font-mono font-bold tabular-nums",
                                isWinner ? "bg-[#ffd731]" : "bg-[#e9e9e9]"
                              )}
                            >
                              {c.structural_score}/100
                            </span>
                          </div>

                          <dl className="grid grid-cols-3 gap-3 text-sm">
                            <div className="bg-[#ffffff] border border-black rounded-[16px] p-3">
                              <dt className="text-xs font-medium text-[#333333]">
                                Issues
                              </dt>
                              <dd className="font-mono text-lg font-bold tabular-nums text-[#000000]">
                                {c.issue_count}
                              </dd>
                            </div>
                            <div className="bg-[#ffffff] border border-black rounded-[16px] p-3">
                              <dt className="text-xs font-medium text-[#333333]">
                                Recs
                              </dt>
                              <dd className="font-mono text-lg font-bold tabular-nums text-[#000000]">
                                {c.recommendation_count}
                              </dd>
                            </div>
                            <div className="bg-[#ffffff] border border-black rounded-[16px] p-3">
                              <dt className="text-xs font-medium text-[#333333]">
                                Est. tokens
                              </dt>
                              <dd className="font-mono text-lg font-bold tabular-nums text-[#000000]">
                                {c.estimated_tokens}
                              </dd>
                            </div>
                          </dl>

                          {c.pass_rate !== null && c.pass_rate !== undefined && (
                            <div className="slush-badge inline-flex items-center px-4 py-1.5 rounded-full border border-black bg-[#ffffff] text-[#000000] text-sm font-mono font-bold tabular-nums">
                              Pass rate: {(c.pass_rate * 100).toFixed(1)}%
                              {c.avg_latency_ms !== null &&
                              c.avg_latency_ms !== undefined
                                ? ` · Avg ${c.avg_latency_ms} ms`
                                : ""}
                            </div>
                          )}

                          {c.strengths.length > 0 && (
                            <div className="space-y-1 text-sm">
                              <p className="font-bold text-[#000000]">
                                Strengths
                              </p>
                              <p className="text-[#000000] leading-relaxed">
                                {c.strengths.join(", ")}
                              </p>
                            </div>
                          )}

                          {c.weaknesses.length > 0 && (
                            <div className="space-y-1 text-sm">
                              <p className="font-bold text-[#000000]">
                                Weaknesses
                              </p>
                              <p className="text-[#000000] leading-relaxed">
                                {c.weaknesses.join("; ")}
                              </p>
                            </div>
                          )}
                        </article>
                      );
                    })}
                  </div>

                  {/* Live test run results */}
                  {report.test_runs && report.test_runs.length > 0 && (
                    <div className="slush-card bg-[#ffffff] border border-black rounded-[28px] p-5 sm:p-7 space-y-5">
                      <h2 className="text-xl font-bold tracking-tight text-[#000000]">
                        Execution test results
                      </h2>
                      {report.test_runs.map((run, idx) => (
                        <div
                          key={idx}
                          className="space-y-4 border-t border-black pt-5 first:border-t-0 first:pt-0"
                        >
                          <div className="flex flex-wrap items-center gap-3 text-xs font-mono">
                            <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#dceeff] text-[#000000] font-bold">
                              {run.provider}/{run.model}
                            </span>
                            <span className="text-[#000000] tabular-nums">
                              Pass {run.passed_cases}/{run.total_cases} · Errors{" "}
                              {run.error_cases}
                              {run.avg_latency_ms !== null &&
                              run.avg_latency_ms !== undefined
                                ? ` · Avg ${run.avg_latency_ms} ms`
                                : ""}
                              {run.total_tokens !== null &&
                              run.total_tokens !== undefined
                                ? ` · ${run.total_tokens} tok`
                                : " · token usage unavailable"}
                            </span>
                          </div>

                          <div className="divide-y divide-black border-t border-b border-black">
                            {run.results.map((r) => (
                              <div
                                key={`${r.prompt_label}-${r.test_case_id}`}
                                className="py-4 space-y-2.5"
                              >
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <span className="font-mono text-sm font-semibold text-[#000000]">
                                    {r.prompt_label} / {r.test_case_id}
                                  </span>
                                  <span
                                    className={cn(
                                      "slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black text-xs font-mono font-bold",
                                      r.checks_passed
                                        ? "bg-[#000000] text-[#ffffff]"
                                        : "bg-[#fb4903] text-[#000000]"
                                    )}
                                  >
                                    {r.checks_passed
                                      ? "PASS"
                                      : r.error
                                      ? "ERROR"
                                      : "FAIL"}
                                  </span>
                                </div>
                                {r.error && (
                                  <p className="text-sm font-medium text-[#000000]">
                                    {r.error}
                                  </p>
                                )}
                                {r.failed_checks.length > 0 && (
                                  <p className="text-sm text-[#000000]">
                                    {r.failed_checks.join("; ")}
                                  </p>
                                )}
                                {r.output && (
                                  <pre className="p-4 rounded-[16px] bg-[#e9e9e9] border border-black text-xs font-mono whitespace-pre-wrap break-words max-h-48 overflow-y-auto text-[#000000]">
                                    {r.output}
                                  </pre>
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              ) : null}
            </div>
          </section>
        )}
      </main>

      <Footer />
    </div>
  );
}
