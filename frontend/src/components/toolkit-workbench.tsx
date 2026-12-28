"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  Check,
  Copy,
  Loader2,
  AlertTriangle,
  Info,
  RotateCcw,
  FolderOpen,
  ArrowRight,
  Sparkles,
  CheckCircle2,
} from "lucide-react";
import {
  api,
  type EvaluationResult,
  type ImprovePromptResult,
  type LintReport,
  type ToolkitStatus,
} from "@/lib/api";
import { CheckSticker, CoinSticker } from "@/components/slush-graphics";
import { cn } from "@/lib/utils";
import { toast } from "sonner";

const RUBRICS = [
  { id: "general", label: "General" },
  { id: "coding", label: "Coding" },
  { id: "creative", label: "Creative" },
  { id: "analyst", label: "Data Analysis" },
  { id: "agent_system", label: "Agent System Prompt" },
  { id: "tool_use", label: "Tool Description" },
  { id: "rag", label: "RAG Grounding" },
];

const SAMPLE_PROMPT = `Extract the vendor name, invoice date, and total amount from the text below and return JSON.

Invoice:
{{invoice_text}}`;

type InspectorTab = "findings" | "evaluation" | "revision";
const TAB_ORDER: InspectorTab[] = ["findings", "evaluation", "revision"];

function SeverityTag({
  severity,
  kind,
}: {
  severity: string;
  kind: "issue" | "recommendation";
}) {
  const isIssue = kind === "issue";
  const isHigh = severity === "critical" || severity === "high";

  return (
    <span
      className={cn(
        "slush-badge inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[0.75rem] font-bold uppercase tracking-[0.032em] border border-black whitespace-nowrap",
        isIssue || isHigh
          ? "bg-[#fb4903] text-[#000000]"
          : "bg-[#e9ccff] text-[#000000]"
      )}
    >
      {isIssue || isHigh ? (
        <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
      ) : (
        <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" />
      )}
      <span>
        {severity} · {isIssue ? "Issue" : "Tip"}
      </span>
    </span>
  );
}

export function ToolkitWorkbench() {
  const [prompt, setPrompt] = useState("");
  const [objective, setObjective] = useState("");
  const [rubricId, setRubricId] = useState("general");
  const [promptError, setPromptError] = useState<string | null>(null);
  const [activeAction, setActiveAction] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<InspectorTab>("findings");
  const [lintReport, setLintReport] = useState<LintReport | null>(null);
  const [evalResult, setEvalResult] = useState<EvaluationResult | null>(null);
  const [improveResult, setImproveResult] =
    useState<ImprovePromptResult | null>(null);
  const [toolkitStatus, setToolkitStatus] = useState<ToolkitStatus | null>(null);
  const [showDiff, setShowDiff] = useState(false);
  const [copied, setCopied] = useState(false);
  const reqIdRef = useRef(0);
  const tabRefs = useRef<Partial<Record<InspectorTab, HTMLButtonElement | null>>>(
    {}
  );

  const handleTabKeyDown = (
    e: React.KeyboardEvent<HTMLButtonElement>,
    currentId: InspectorTab
  ) => {
    const idx = TAB_ORDER.indexOf(currentId);
    if (idx === -1) return;
    let nextId: InspectorTab | null = null;
    if (e.key === "ArrowRight") {
      nextId = TAB_ORDER[(idx + 1) % TAB_ORDER.length];
    } else if (e.key === "ArrowLeft") {
      nextId = TAB_ORDER[(idx - 1 + TAB_ORDER.length) % TAB_ORDER.length];
    } else if (e.key === "Home") {
      nextId = TAB_ORDER[0];
    } else if (e.key === "End") {
      nextId = TAB_ORDER[TAB_ORDER.length - 1];
    }
    if (nextId) {
      e.preventDefault();
      setActiveTab(nextId);
      tabRefs.current[nextId]?.focus();
    }
  };

  useEffect(() => {
    let active = true;
    api
      .getToolkitStatus()
      .then((data) => {
        if (active) setToolkitStatus(data);
      })
      .catch(() => {
        if (active) setToolkitStatus(null);
      });
    return () => {
      active = false;
      reqIdRef.current += 1;
    };
  }, []);

  const ensurePrompt = (): boolean => {
    if (!prompt.trim()) {
      setPromptError("Paste or type a prompt above before running checks.");
      document.getElementById("wb-prompt")?.focus();
      return false;
    }
    setPromptError(null);
    return true;
  };

  const runLint = async () => {
    if (!ensurePrompt()) return;
    const reqId = ++reqIdRef.current;
    setActiveAction("lint");
    try {
      const report = await api.lintPrompt({
        prompt,
        objective: objective.trim() || undefined,
        task_type: rubricId,
      });
      if (reqId !== reqIdRef.current) return;
      setLintReport(report);
      setActiveTab("findings");
    } catch (err) {
      if (reqId !== reqIdRef.current) return;
      toast.error(
        err instanceof Error ? err.message : "Could not run prompt lint."
      );
    } finally {
      if (reqId === reqIdRef.current) {
        setActiveAction(null);
      }
    }
  };

  const runEvaluate = async () => {
    if (!ensurePrompt()) return;
    const reqId = ++reqIdRef.current;
    setActiveAction("evaluate");
    try {
      const res = await api.evaluatePrompt({
        prompt,
        objective: objective.trim() || undefined,
        rubric_id: rubricId,
        use_model: true,
      });
      if (reqId !== reqIdRef.current) return;
      setEvalResult(res);
      setLintReport(res.lint_report);
      setActiveTab("evaluation");
      if (res.warning) {
        toast.info(res.warning, { duration: 6500 });
      }
    } catch (err) {
      if (reqId !== reqIdRef.current) return;
      toast.error(
        err instanceof Error ? err.message : "Could not evaluate this prompt."
      );
    } finally {
      if (reqId === reqIdRef.current) {
        setActiveAction(null);
      }
    }
  };

  const runImprove = async () => {
    if (!ensurePrompt()) return;
    const reqId = ++reqIdRef.current;
    setActiveAction("improve");
    try {
      const res = await api.improvePrompt({
        prompt,
        objective: objective.trim() || undefined,
        task_type: rubricId,
      });
      if (reqId !== reqIdRef.current) return;
      setImproveResult(res);
      setLintReport(res.optimized_lint);
      setActiveTab("revision");
      toast.success(`Revised using ${res.provider} / ${res.model}`);
    } catch (err) {
      if (reqId !== reqIdRef.current) return;
      toast.error(
        err instanceof Error
          ? err.message
          : "Configure a free LLM API key (e.g. Google Gemini) to run Improve.",
        { duration: 7000 }
      );
    } finally {
      if (reqId === reqIdRef.current) {
        setActiveAction(null);
      }
    }
  };

  const handleCopy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
      toast.success("Copied to clipboard.");
    } catch {
      toast.error("Copy failed. Select the text and copy manually.");
    }
  };

  const handleClear = () => {
    reqIdRef.current += 1;
    setActiveAction(null);
    setPrompt("");
    setObjective("");
    setPromptError(null);
    setLintReport(null);
    setEvalResult(null);
    setImproveResult(null);
    setShowDiff(false);
    setActiveTab("findings");
  };

  const isBusy = activeAction !== null;
  const wordCount = prompt.trim() ? prompt.trim().split(/\s+/).length : 0;
  const estTokens = prompt.trim() ? Math.max(1, Math.ceil(prompt.length / 4)) : 0;

  return (
    <div className="slush-card-lg overflow-hidden bg-[#ffffff]">
      {/* Unified Editor / Inspector Top Bar */}
      <div className="px-5 sm:px-8 py-4 border-b border-black flex flex-wrap items-center justify-between gap-3 bg-[#ffffff]">
        <div className="flex items-center gap-3 flex-wrap">
          <span className="font-display text-2xl tracking-tight text-[#000000] leading-none">
            Workbench
          </span>
          {toolkitStatus && (
            <Link
              href="/integrations#providers"
              className={cn(
                "inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full border border-black text-[0.75rem] font-bold uppercase tracking-[0.032em] whitespace-nowrap transition-colors min-h-[44px]",
                toolkitStatus.llm.configured
                  ? "bg-[#000000] text-[#ffffff] hover:bg-[#222222]"
                  : "bg-[#ffd731] text-[#000000] hover:bg-[#e9e9e9]"
              )}
            >
              <span
                className={cn(
                  "h-2 w-2 rounded-full shrink-0",
                  toolkitStatus.llm.configured ? "bg-[#ffffff]" : "bg-[#000000]"
                )}
                aria-hidden="true"
              />
              <span>
                {toolkitStatus.llm.configured
                  ? `${toolkitStatus.llm.provider} · ${toolkitStatus.llm.model}`
                  : "Instant mode · AI off"}
              </span>
            </Link>
          )}
        </div>

        <Link
          href="/dashboard"
          className="slush-ghost px-4 text-[0.75rem] uppercase"
        >
          <FolderOpen className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Projects &amp; Files</span>
          <ArrowRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        </Link>
      </div>

      {/* Main Split Pane: Left White Editor | Right Sky Wash Results */}
      <div className="grid grid-cols-1 lg:grid-cols-2">
        {/* LEFT PANE: Prompt Editor */}
        <div className="p-5 sm:p-8 flex flex-col gap-5 bg-[#ffffff] lg:border-r border-black">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="sm:col-span-2 space-y-1.5">
              <label
                htmlFor="wb-objective"
                className="block text-tier-small font-bold uppercase tracking-[0.032em] text-[#000000]"
              >
                Objective
              </label>
              <input
                id="wb-objective"
                type="text"
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                placeholder="Extract invoice fields as JSON"
                className="slush-field w-full min-h-[44px] px-4 text-base"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="wb-rubric"
                className="block text-tier-small font-bold uppercase tracking-[0.032em] text-[#000000]"
              >
                Rubric
              </label>
              <select
                id="wb-rubric"
                value={rubricId}
                onChange={(e) => setRubricId(e.target.value)}
                className="slush-field w-full min-h-[44px] px-3.5 text-base font-medium cursor-pointer"
              >
                {RUBRICS.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="space-y-1.5 flex-1 flex flex-col">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label
                htmlFor="wb-prompt"
                className="text-tier-small font-bold uppercase tracking-[0.032em] text-[#000000]"
              >
                Prompt
              </label>
              {!prompt && (
                <button
                  type="button"
                  onClick={() => {
                    setPrompt(SAMPLE_PROMPT);
                    setObjective("Extract structured invoice fields as JSON");
                    setRubricId("general");
                    setPromptError(null);
                  }}
                  className="slush-ghost min-h-[44px] px-4 text-[0.75rem] uppercase cursor-pointer"
                >
                  Insert example
                </button>
              )}
            </div>

            <textarea
              id="wb-prompt"
              value={prompt}
              onChange={(e) => {
                setPrompt(e.target.value);
                if (promptError && e.target.value.trim()) setPromptError(null);
              }}
              placeholder="Write or paste a prompt, system instruction, or tool description..."
              aria-invalid={Boolean(promptError)}
              aria-describedby={promptError ? "wb-prompt-error" : undefined}
              className={cn(
                "slush-field w-full min-h-[260px] flex-1 p-4 font-mono text-base leading-relaxed resize-y bg-[#ffffff]",
                promptError && "bg-[#fff5f2] border-[#fb4903]"
              )}
            />

            {promptError && (
              <p
                id="wb-prompt-error"
                role="alert"
                className="inline-flex items-center gap-2 rounded-full border border-black bg-[#fb4903] text-[#000000] px-3.5 py-1.5 text-tier-small font-bold self-start mt-1"
              >
                <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{promptError}</span>
              </p>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1 text-tier-caption font-mono text-[#000000]/80">
              <span>
                {wordCount} words · ~{estTokens} est. tokens
              </span>
              {(prompt || objective || lintReport || evalResult || improveResult) && (
                <button
                  type="button"
                  onClick={handleClear}
                  className="inline-flex items-center gap-1.5 font-sans font-bold uppercase text-[0.75rem] text-[#000000] hover:underline min-h-[44px] px-2 cursor-pointer"
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  Clear
                </button>
              )}
            </div>
          </div>

          {/* Action Bar: Black Primary CTA 'Run Lint' + White Ghost Buttons */}
          <div className="flex flex-wrap items-center gap-2.5 pt-4 border-t border-black">
            <button
              type="button"
              disabled={isBusy}
              onClick={runLint}
              className="slush-cta px-6 text-tier-small uppercase cursor-pointer"
            >
              {activeAction === "lint" && (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              )}
              <span>Run Lint</span>
            </button>

            <button
              type="button"
              disabled={isBusy}
              onClick={runEvaluate}
              className="slush-ghost px-5 text-tier-small uppercase cursor-pointer"
            >
              {activeAction === "evaluate" && (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              )}
              <span>Evaluate</span>
            </button>

            <button
              type="button"
              disabled={isBusy}
              onClick={runImprove}
              className="slush-ghost px-5 text-tier-small uppercase cursor-pointer"
            >
              {activeAction === "improve" ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Sparkles className="h-4 w-4 shrink-0" aria-hidden="true" />
              )}
              <span>Improve (LLM)</span>
            </button>
          </div>
        </div>

        {/* RIGHT PANE: #dceeff Sky Wash Results Inspector */}
        <div className="flex flex-col bg-[#dceeff] border-t lg:border-t-0 border-black">
          {/* Pill Tab Switcher */}
          <div
            role="tablist"
            aria-label="Inspection results"
            className="flex flex-wrap items-center gap-1.5 px-5 sm:px-8 py-4 border-b border-black bg-[#dceeff]"
          >
            {(
              [
                {
                  id: "findings",
                  label: lintReport
                    ? `Findings (${lintReport.findings.length})`
                    : "Findings",
                },
                { id: "evaluation", label: "Evaluation" },
                { id: "revision", label: "Revision" },
              ] as Array<{ id: InspectorTab; label: string }>
            ).map((tab) => {
              const selected = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  ref={(el) => {
                    tabRefs.current[tab.id] = el;
                  }}
                  id={`wb-tab-${tab.id}`}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  aria-controls={`wb-panel-${tab.id}`}
                  tabIndex={selected ? 0 : -1}
                  onClick={() => setActiveTab(tab.id)}
                  onKeyDown={(e) => handleTabKeyDown(e, tab.id)}
                  className={cn(
                    "slush-pill px-4 text-[0.75rem] cursor-pointer",
                    selected && "slush-pill-active"
                  )}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div className="p-5 sm:p-8 flex-1 space-y-5">
            {/* FINDINGS TAB */}
            {activeTab === "findings" && (
              <div
                id="wb-panel-findings"
                role="tabpanel"
                aria-labelledby="wb-tab-findings"
                tabIndex={0}
              >
                {!lintReport ? (
                  <div className="slush-card p-8 text-center flex flex-col items-center gap-3 bg-[#ffffff]">
                    <CoinSticker className="h-14 w-14" />
                    <p className="font-display text-2xl text-[#000000] leading-none">
                      Ready to Lint
                    </p>
                    <p className="text-tier-small text-[#000000]/80 max-w-sm">
                      Click <strong>Run Lint</strong> to inspect missing context,
                      undefined variables, contradictions, and injection risks
                      instantly with zero tokens.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {/* #ffd731 Sunburst Score Tile */}
                    <div className="slush-card bg-[#ffd731] p-5 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex items-baseline gap-2">
                          <span className="font-display text-5xl tabular-nums text-[#000000] leading-none">
                            {lintReport.structural_score}
                          </span>
                          <span className="text-tier-small font-bold uppercase tracking-[0.032em] text-[#000000]">
                            / 100 Structural
                          </span>
                        </div>
                        <span className="slush-badge inline-flex items-center gap-1.5 px-3 py-1 rounded-full border border-black bg-[#ffffff] text-[#000000] text-[0.75rem] font-bold uppercase tracking-[0.032em]">
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                          Instant Check · No Tokens
                        </span>
                      </div>

                      <div className="h-3 w-full rounded-full border border-black bg-[#ffffff] overflow-hidden">
                        <div
                          className={cn(
                            "h-full transition-all duration-300",
                            lintReport.structural_score >= 80
                              ? "bg-[#000000]"
                              : lintReport.structural_score >= 60
                              ? "bg-[#5c4ade]"
                              : "bg-[#fb4903]"
                          )}
                          style={{ width: `${lintReport.structural_score}%` }}
                        />
                      </div>

                      <div className="flex flex-wrap items-center gap-2 pt-0.5">
                        <span className="slush-badge inline-flex items-center gap-1.5 px-3 py-1 rounded-full border border-black bg-[#fb4903] text-[#000000] text-[0.75rem] font-bold uppercase tracking-[0.032em]">
                          {lintReport.issue_count} Issue
                          {lintReport.issue_count === 1 ? "" : "s"}
                        </span>
                        <span className="slush-badge inline-flex items-center gap-1.5 px-3 py-1 rounded-full border border-black bg-[#e9ccff] text-[#000000] text-[0.75rem] font-bold uppercase tracking-[0.032em]">
                          {lintReport.recommendation_count} Tip
                          {lintReport.recommendation_count === 1 ? "" : "s"}
                        </span>
                      </div>
                    </div>

                    {lintReport.findings.length === 0 ? (
                      <div className="slush-card bg-[#ffffff] p-5 flex items-center gap-3">
                        <CheckSticker className="h-10 w-10 shrink-0" />
                        <p className="text-tier-small font-bold text-[#000000]">
                          Clean pass. No structural issues or recommendations found.
                        </p>
                      </div>
                    ) : (
                      <ul className="space-y-3">
                        {lintReport.findings.map((f) => {
                          const isIssue = f.kind === "issue";
                          return (
                            <li
                              key={f.id}
                              className={cn(
                                "slush-card p-4 space-y-2",
                                isIssue ? "bg-[#e9ccff]" : "bg-[#ffffff]"
                              )}
                            >
                              <div className="flex flex-wrap items-center gap-2">
                                <SeverityTag severity={f.severity} kind={f.kind} />
                                <code className="text-tier-caption font-mono font-bold text-[#000000] break-all">
                                  {f.rule}
                                </code>
                              </div>
                              <p className="text-tier-small text-[#000000]">
                                {f.explanation}
                              </p>
                              <p className="text-tier-small text-[#000000]">
                                <span className="slush-badge inline-flex items-center px-2 py-0.5 mr-1.5 rounded-full border border-black bg-[#ffd731] text-[#000000] text-[0.75rem] font-bold uppercase">
                                  Fix
                                </span>
                                {f.suggested_fix}
                              </p>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* EVALUATION TAB */}
            {activeTab === "evaluation" && (
              <div
                id="wb-panel-evaluation"
                role="tabpanel"
                aria-labelledby="wb-tab-evaluation"
                tabIndex={0}
              >
                {!evalResult ? (
                  <div className="slush-card p-8 text-center flex flex-col items-center gap-3 bg-[#ffffff]">
                    <CheckSticker className="h-14 w-14" />
                    <p className="font-display text-2xl text-[#000000] leading-none">
                      No Evaluation Yet
                    </p>
                    <p className="text-tier-small text-[#000000]/80 max-w-sm">
                      Click <strong>Evaluate</strong> to view weighted rubric
                      scores, plus AI-assisted feedback when a model provider is
                      connected.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {/* #ffd731 Sunburst Summary Tile */}
                    <div className="slush-card bg-[#ffd731] p-5 flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <p className="font-display text-2xl text-[#000000] leading-none">
                          {evalResult.rubric_id.replace(/_/g, " ")} Rubric
                        </p>
                        <p className="text-tier-caption font-mono font-bold text-[#000000] mt-1">
                          v{evalResult.rubric_version} · Structural{" "}
                          {evalResult.structural_score}/100
                          {evalResult.model_score !== null &&
                          evalResult.model_score !== undefined
                            ? ` · Model ${evalResult.model_score}/100`
                            : ""}
                        </p>
                      </div>
                      <span className="font-display text-4xl tabular-nums text-[#000000] leading-none">
                        {evalResult.model_score ?? evalResult.structural_score}
                      </span>
                    </div>

                    {evalResult.warning && (
                      <div className="slush-card bg-[#ffffff] p-4 flex items-start gap-2.5 text-tier-small text-[#000000]">
                        <span className="h-6 w-6 rounded-full border border-black bg-[#ffd731] flex items-center justify-center shrink-0">
                          <Info className="h-3.5 w-3.5" aria-hidden="true" />
                        </span>
                        <span>{evalResult.warning}</span>
                      </div>
                    )}

                    <div className="slush-card bg-[#ffffff] p-5 space-y-3">
                      <h3 className="text-[0.75rem] font-bold uppercase tracking-[0.04em] text-[#000000]">
                        Structural Checks
                      </h3>
                      <div className="space-y-3">
                        {evalResult.structural_criteria.map((c) => (
                          <div key={c.criterion} className="space-y-1">
                            <div className="flex justify-between text-tier-small font-semibold text-[#000000]">
                              <span className="capitalize">
                                {c.criterion.replace(/_/g, " ")}
                              </span>
                              <span className="font-mono tabular-nums">
                                {c.score}/{c.max_score}
                              </span>
                            </div>
                            <div className="h-2.5 rounded-full border border-black bg-[#e9e9e9] overflow-hidden">
                              <div
                                className="h-full bg-[#000000]"
                                style={{
                                  width: `${Math.round(
                                    (c.score / c.max_score) * 100
                                  )}%`,
                                }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    {evalResult.model_criteria.length > 0 && (
                      <div className="slush-card bg-[#e9ccff] p-5 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="text-[0.75rem] font-bold uppercase tracking-[0.04em] text-[#000000]">
                            Model-Assisted Judgment
                          </h3>
                          <span className="slush-badge px-2.5 py-0.5 rounded-full border border-black bg-[#5c4ade] text-[#ffffff] text-[0.75rem] font-mono font-bold">
                            {evalResult.provider}/{evalResult.model}
                          </span>
                        </div>
                        {evalResult.model_summary && (
                          <p className="text-tier-small text-[#000000]">
                            {evalResult.model_summary}
                          </p>
                        )}
                        <div className="space-y-3">
                          {evalResult.model_criteria.map((c) => (
                            <div key={c.criterion} className="space-y-1">
                              <div className="flex justify-between text-tier-small font-semibold text-[#000000]">
                                <span className="capitalize">
                                  {c.criterion.replace(/_/g, " ")}
                                </span>
                                <span className="font-mono tabular-nums">
                                  {c.score}/{c.max_score}
                                </span>
                              </div>
                              <div className="h-2.5 rounded-full border border-black bg-[#ffffff] overflow-hidden">
                                <div
                                  className="h-full bg-[#5c4ade]"
                                  style={{
                                    width: `${Math.round(
                                      (c.score / c.max_score) * 100
                                    )}%`,
                                  }}
                                />
                              </div>
                              <p className="text-tier-caption text-[#000000]/85">
                                {c.explanation}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* REVISION TAB */}
            {activeTab === "revision" && (
              <div
                id="wb-panel-revision"
                role="tabpanel"
                aria-labelledby="wb-tab-revision"
                tabIndex={0}
              >
                {!improveResult ? (
                  <div className="slush-card p-8 text-center flex flex-col items-center gap-3 bg-[#ffffff]">
                    <Sparkles className="h-10 w-10 text-[#000000]" aria-hidden="true" />
                    <p className="font-display text-2xl text-[#000000] leading-none">
                      No Revision Yet
                    </p>
                    <p className="text-tier-small text-[#000000]/80 max-w-sm">
                      Configure a free LLM key such as Google Gemini (
                      <code className="font-mono font-bold">gemini-2.5-flash</code>)
                      and click <strong>Improve (LLM)</strong>.
                    </p>
                    <Link
                      href="/integrations#providers"
                      className="slush-cta px-5 text-[0.75rem] uppercase mt-1"
                    >
                      Set up free LLM API
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="slush-badge px-3 py-1 rounded-full border border-black bg-[#5c4ade] text-[#ffffff] text-[0.75rem] font-mono font-bold">
                          {improveResult.provider}/{improveResult.model}
                        </span>
                        <span className="slush-badge px-3 py-1 rounded-full border border-black bg-[#ffd731] text-[#000000] text-[0.75rem] font-mono font-bold">
                          Lint {improveResult.original_lint.structural_score} →{" "}
                          {improveResult.optimized_lint.structural_score}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        {improveResult.diff && (
                          <button
                            type="button"
                            onClick={() => setShowDiff((d) => !d)}
                            className="slush-ghost px-4 text-[0.75rem] uppercase cursor-pointer"
                          >
                            {showDiff ? "Show final" : "Show diff"}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() =>
                            handleCopy(improveResult.optimized_prompt)
                          }
                          className="slush-ghost px-4 text-[0.75rem] uppercase cursor-pointer"
                        >
                          {copied ? (
                            <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
                          ) : (
                            <Copy className="h-4 w-4 shrink-0" aria-hidden="true" />
                          )}
                          <span>{copied ? "Copied" : "Copy"}</span>
                        </button>
                      </div>
                    </div>

                    <pre className="slush-card p-4 bg-[#ffffff] font-mono text-tier-small text-[#000000] whitespace-pre-wrap overflow-x-auto max-h-80">
                      {showDiff && improveResult.diff
                        ? improveResult.diff
                        : improveResult.optimized_prompt}
                    </pre>

                    <div className="slush-card bg-[#e9ccff] p-4 space-y-2">
                      <p className="text-tier-small font-semibold text-[#000000]">
                        {improveResult.change_summary}
                      </p>
                      {improveResult.changes_made.length > 0 && (
                        <ul className="list-disc pl-5 space-y-1 text-tier-small text-[#000000]">
                          {improveResult.changes_made.map((item, idx) => (
                            <li key={idx}>{item}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Honest Disclaimer Footer inside Inspector */}
          <div className="px-5 sm:px-8 py-4 mt-auto border-t border-black bg-[#dceeff] flex items-start gap-2.5 text-tier-caption text-[#000000]">
            <AlertTriangle
              className="h-4 w-4 shrink-0 mt-0.5"
              aria-hidden="true"
            />
            <span>
              Structural checks inspect prompt text only. Use{" "}
              <Link href="/compare" className="underline font-bold text-[#000000]">
                Compare &amp; Test
              </Link>{" "}
              to verify actual runtime model outputs.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
