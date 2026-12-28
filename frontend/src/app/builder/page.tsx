"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Copy,
  Check,
  Hammer,
  Loader2,
  RotateCcw,
  Download,
  Terminal,
  FileCode2,
  Braces,
  ArrowUpRight,
} from "lucide-react";
import { Header } from "@/components/header";
import { Footer } from "@/components/footer";
import { api, type BuildPromptResult } from "@/lib/api";
import { consumeHandoff, setHandoff } from "@/lib/workspace-handoff";
import {
  buildCliCommand,
  buildMcpPayload,
  buildSkillStub,
  downloadTextFile,
  formatPromptAsMarkdown,
} from "@/lib/export-utils";
import { toast } from "sonner";
import { cn } from "@/lib/utils";

const EXAMPLE_FIELDS = {
  objective: "Summarize incoming customer support tickets into JSON triage tags",
  role: "Senior support triage engineer",
  audience: "Backend engineering and support leads",
  taskDescription:
    "Read the ticket text and customer tier, assign severity and category, and write a concise one-sentence summary.",
  background:
    "Our product handles billing, API integrations, and SSO logins. Billing outages affecting enterprise accounts are urgent.",
  variablesText: "ticket_text, customer_tier",
  constraintsText:
    "Return valid JSON only with no markdown fences\nDo not invent facts not present in the ticket\nKeep summary under 25 words",
  outputFormat:
    '{"severity": "low|medium|high|critical", "category": "billing|api|auth|other", "summary": "string"}',
  failureHandling:
    'If the ticket text is empty or unreadable, return {"error": "insufficient_input"}. Use null for any field that cannot be determined.',
};

export default function BuilderPage() {
  const router = useRouter();
  const [objective, setObjective] = useState("");
  const [role, setRole] = useState("");
  const [taskDescription, setTaskDescription] = useState("");
  const [background, setBackground] = useState("");
  const [audience, setAudience] = useState("");
  const [variablesText, setVariablesText] = useState("");
  const [constraintsText, setConstraintsText] = useState("");
  const [outputFormat, setOutputFormat] = useState("");
  const [failureHandling, setFailureHandling] = useState("");
  const [style, setStyle] = useState<"markdown" | "xml">("markdown");
  const [objectiveError, setObjectiveError] = useState<string | null>(null);
  const [isBuilding, setIsBuilding] = useState(false);
  const [buildMode, setBuildMode] = useState<"deterministic" | "llm" | null>(
    null
  );
  const [result, setResult] = useState<BuildPromptResult | null>(null);
  const [copied, setCopied] = useState(false);
  const reqIdRef = useRef(0);
  const abortControllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      const handoff = consumeHandoff("builder");
      if (!handoff) return;
      if (handoff.objective) setObjective(handoff.objective);
      if (handoff.prompt) setTaskDescription(handoff.prompt);
      toast.info("Loaded draft context into Builder.");
    });
    return () => {
      active = false;
      reqIdRef.current += 1;
      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
    };
  }, []);

  const loadExample = () => {
    setObjective(EXAMPLE_FIELDS.objective);
    setRole(EXAMPLE_FIELDS.role);
    setAudience(EXAMPLE_FIELDS.audience);
    setTaskDescription(EXAMPLE_FIELDS.taskDescription);
    setBackground(EXAMPLE_FIELDS.background);
    setVariablesText(EXAMPLE_FIELDS.variablesText);
    setConstraintsText(EXAMPLE_FIELDS.constraintsText);
    setOutputFormat(EXAMPLE_FIELDS.outputFormat);
    setFailureHandling(EXAMPLE_FIELDS.failureHandling);
    setObjectiveError(null);
  };

  const resetForm = () => {
    reqIdRef.current += 1;
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setIsBuilding(false);
    setBuildMode(null);
    setObjective("");
    setRole("");
    setAudience("");
    setTaskDescription("");
    setBackground("");
    setVariablesText("");
    setConstraintsText("");
    setOutputFormat("");
    setFailureHandling("");
    setStyle("markdown");
    setObjectiveError(null);
    setResult(null);
  };

  const handleBuild = async (refine: boolean) => {
    if (!objective.trim()) {
      setObjectiveError(
        "Please enter an objective so we know what the prompt should accomplish."
      );
      document.getElementById("b-obj")?.focus();
      return;
    }
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    const reqId = ++reqIdRef.current;

    setObjectiveError(null);
    setIsBuilding(true);
    setBuildMode(refine ? "llm" : "deterministic");
    try {
      const res = await api.buildPrompt(
        {
          requirements: {
            objective: objective.trim(),
            role: role.trim() || undefined,
            task_description: taskDescription.trim() || undefined,
            background: background.trim() || undefined,
            audience: audience.trim() || undefined,
            input_variables: variablesText
              .split(",")
              .map((v) => v.trim())
              .filter(Boolean),
            constraints: constraintsText
              .split("\n")
              .map((c) => c.trim())
              .filter(Boolean),
            output_format: outputFormat.trim() || undefined,
            failure_handling: failureHandling.trim() || undefined,
            delimiter_style: style,
          },
          refine_with_llm: refine,
        },
        controller.signal
      );
      if (reqId !== reqIdRef.current) return;
      setResult(res);
      toast.success(
        refine
          ? "Prompt built and refined with AI."
          : "Prompt built and ready."
      );
    } catch (err) {
      if (reqId !== reqIdRef.current) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
      toast.error(err instanceof Error ? err.message : "Failed to build prompt");
    } finally {
      if (reqId === reqIdRef.current) {
        setIsBuilding(false);
        setBuildMode(null);
      }
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
    }
  };

  const handleCopy = async () => {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(result.prompt);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
      toast.success("Prompt copied to clipboard.");
    } catch {
      toast.error("Copy failed. Select the text and copy manually.");
    }
  };

  const handleCopyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      toast.success(`${label} copied to clipboard.`);
    } catch {
      toast.error("Copy failed. Select the text and copy manually.");
    }
  };

  const handleDownloadMd = () => {
    if (!result) return;
    const md = formatPromptAsMarkdown({
      title: objective.trim() || "Built Prompt",
      prompt: result.prompt,
      objective: objective.trim() || undefined,
      score: result.lint_report.structural_score,
      estimatedTokens: result.estimated_tokens,
      notes:
        result.sections_included.length > 0
          ? [`Sections: ${result.sections_included.join(", ")}`]
          : undefined,
    });
    const ok = downloadTextFile(
      "built-prompt.md",
      md,
      "text/markdown;charset=utf-8"
    );
    if (ok) toast.success("Markdown downloaded.");
  };

  const handleTestInWorkbench = () => {
    if (!result) return;
    setHandoff("workbench", {
      prompt: result.prompt,
      objective: objective.trim() || undefined,
      source: "builder",
    });
    router.push("/#workbench");
  };

  return (
    <div className="min-h-[100svh] flex flex-col bg-[#ffffff] text-[#000000]">
      <Header />

      <main className="flex-1">
        {/* Band 1: Sky Wash Header */}
        <section className="bg-[#dceeff] border-b border-black">
          <div className="page-container py-10 sm:py-14 flex flex-col lg:flex-row lg:items-end justify-between gap-6">
            <div className="space-y-4 max-w-2xl">
              <span className="slush-badge inline-flex items-center gap-2 bg-[#ffffff] text-[#000000] border border-black rounded-full px-3.5 py-1 text-xs font-bold uppercase tracking-[0.032em]">
                <span
                  className="h-2.5 w-2.5 rounded-full bg-[#4da2ff] border border-black"
                  aria-hidden="true"
                />
                Offline-first prompt assembly
              </span>
              <h1 className="slush-display text-[#000000]">
                STRUCTURED BUILDER
              </h1>
              <p className="text-base sm:text-lg text-[#000000] leading-relaxed max-w-xl">
                Assemble clean, checked prompts from structured requirements.
                Instant builds run without using AI tokens.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3 shrink-0">
              <button
                type="button"
                onClick={loadExample}
                className="slush-ghost min-h-[44px] px-5 rounded-full bg-[#ffffff] text-[#000000] border border-black text-sm font-medium inline-flex items-center justify-center hover:bg-[#e9e9e9] transition-colors cursor-pointer"
              >
                Load example
              </button>
              <button
                type="button"
                onClick={resetForm}
                className="slush-ghost min-h-[44px] px-5 rounded-full bg-[#ffffff] text-[#000000] border border-black text-sm font-medium inline-flex items-center justify-center gap-2 hover:bg-[#e9e9e9] transition-colors cursor-pointer"
                aria-label="Reset form"
              >
                <RotateCcw className="h-4 w-4" aria-hidden="true" />
                Reset
              </button>
            </div>
          </div>
        </section>

        {/* Band 2: Paper White Split-Pane Builder */}
        <section className="bg-[#ffffff]">
          <div className="page-container py-10 sm:py-12">
            <div className="slush-card-lg bg-[#ffffff] border border-black rounded-[28px] overflow-hidden">
              <div className="grid grid-cols-1 lg:grid-cols-2 lg:divide-x divide-black">
                {/* Left: Requirements Form */}
                <form
                  noValidate
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleBuild(false);
                  }}
                  className="p-5 sm:p-8 space-y-5"
                >
                  <div className="flex items-center justify-between gap-2 pb-3 border-b border-black">
                    <h2 className="text-lg font-bold tracking-tight text-[#000000]">
                      Requirements
                    </h2>
                    <span className="slush-badge inline-flex items-center bg-[#e9e9e9] text-[#000000] border border-black rounded-full px-3 py-0.5 text-xs font-bold uppercase tracking-[0.032em]">
                      * Required
                    </span>
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="b-obj"
                      className="block text-sm font-semibold text-[#000000]"
                    >
                      Objective <span aria-hidden="true">*</span>
                    </label>
                    <input
                      id="b-obj"
                      type="text"
                      required
                      value={objective}
                      onChange={(e) => {
                        setObjective(e.target.value);
                        if (objectiveError && e.target.value.trim()) {
                          setObjectiveError(null);
                        }
                      }}
                      placeholder="Summarize support tickets into JSON triage tags"
                      aria-invalid={Boolean(objectiveError)}
                      aria-describedby={objectiveError ? "b-obj-error" : undefined}
                      className={cn(
                        "slush-field w-full min-h-[44px] px-4 rounded-[20px] border bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555]",
                        objectiveError ? "border-[#fb4903]" : "border-black"
                      )}
                    />
                    {objectiveError && (
                      <p
                        id="b-obj-error"
                        role="alert"
                        className="inline-flex items-center gap-2 text-sm font-medium text-[#000000] bg-[#fb4903] border border-black rounded-full px-3.5 py-1 mt-1"
                      >
                        {objectiveError}
                      </p>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="space-y-1.5">
                      <label
                        htmlFor="b-role"
                        className="block text-sm font-semibold text-[#000000]"
                      >
                        Role / operating context
                      </label>
                      <input
                        id="b-role"
                        type="text"
                        value={role}
                        onChange={(e) => setRole(e.target.value)}
                        placeholder="Senior support triage engineer"
                        className="slush-field w-full min-h-[44px] px-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555]"
                      />
                    </div>
                    <div className="space-y-1.5">
                      <label
                        htmlFor="b-aud"
                        className="block text-sm font-semibold text-[#000000]"
                      >
                        Audience
                      </label>
                      <input
                        id="b-aud"
                        type="text"
                        value={audience}
                        onChange={(e) => setAudience(e.target.value)}
                        placeholder="Backend engineers"
                        className="slush-field w-full min-h-[44px] px-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555]"
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="b-task"
                      className="block text-sm font-semibold text-[#000000]"
                    >
                      Task description
                    </label>
                    <textarea
                      id="b-task"
                      value={taskDescription}
                      onChange={(e) => setTaskDescription(e.target.value)}
                      placeholder="Describe the steps, inputs, and expected reasoning scope..."
                      className="slush-field w-full min-h-[96px] p-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555] resize-y"
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="b-bg"
                      className="block text-sm font-semibold text-[#000000]"
                    >
                      Background context
                    </label>
                    <textarea
                      id="b-bg"
                      value={background}
                      onChange={(e) => setBackground(e.target.value)}
                      placeholder="Optional domain facts or policy rules..."
                      className="slush-field w-full min-h-[80px] p-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555] resize-y"
                    />
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="space-y-1.5">
                      <label
                        htmlFor="b-vars"
                        className="block text-sm font-semibold text-[#000000]"
                      >
                        Input variables
                      </label>
                      <input
                        id="b-vars"
                        type="text"
                        value={variablesText}
                        onChange={(e) => setVariablesText(e.target.value)}
                        placeholder="ticket_text, customer_tier"
                        className="slush-field w-full min-h-[44px] px-4 rounded-[20px] border border-black bg-[#ffffff] text-base font-mono text-[#000000] placeholder:text-[#555555]"
                      />
                      <p className="text-xs text-[#333333]">
                        Comma-separated variable names.
                      </p>
                    </div>
                    <div className="space-y-1.5">
                      <label
                        htmlFor="b-style"
                        className="block text-sm font-semibold text-[#000000]"
                      >
                        Delimiter style
                      </label>
                      <select
                        id="b-style"
                        value={style}
                        onChange={(e) =>
                          setStyle(e.target.value as "markdown" | "xml")
                        }
                        className="slush-field w-full min-h-[44px] px-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000]"
                      >
                        <option value="markdown">Markdown headings</option>
                        <option value="xml">XML tags</option>
                      </select>
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="b-con"
                      className="block text-sm font-semibold text-[#000000]"
                    >
                      Constraints (one per line)
                    </label>
                    <textarea
                      id="b-con"
                      value={constraintsText}
                      onChange={(e) => setConstraintsText(e.target.value)}
                      placeholder={"Return valid JSON only\nDo not invent missing fields"}
                      className="slush-field w-full min-h-[96px] p-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555] resize-y"
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="b-fmt"
                      className="block text-sm font-semibold text-[#000000]"
                    >
                      Output format
                    </label>
                    <input
                      id="b-fmt"
                      type="text"
                      value={outputFormat}
                      onChange={(e) => setOutputFormat(e.target.value)}
                      placeholder='{"severity": "string", "summary": "string"}'
                      className="slush-field w-full min-h-[44px] px-4 rounded-[20px] border border-black bg-[#ffffff] text-base font-mono text-[#000000] placeholder:text-[#555555]"
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label
                      htmlFor="b-fail"
                      className="block text-sm font-semibold text-[#000000]"
                    >
                      Failure &amp; edge-case handling
                    </label>
                    <input
                      id="b-fail"
                      type="text"
                      value={failureHandling}
                      onChange={(e) => setFailureHandling(e.target.value)}
                      placeholder="Use null when a required field cannot be determined"
                      className="slush-field w-full min-h-[44px] px-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555]"
                    />
                  </div>

                  <div className="flex flex-col sm:flex-row gap-3 pt-4 border-t border-black">
                    <button
                      type="submit"
                      disabled={isBuilding}
                      className="slush-cta flex-1 min-h-[44px] px-6 rounded-full bg-[#000000] text-[#ffffff] border border-black text-sm font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-55 cursor-pointer"
                    >
                      {isBuilding && buildMode === "deterministic" ? (
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      ) : (
                        <Hammer className="h-4 w-4" aria-hidden="true" />
                      )}
                      Build prompt (no LLM)
                    </button>
                    <button
                      type="button"
                      disabled={isBuilding}
                      onClick={() => handleBuild(true)}
                      className="slush-ghost min-h-[44px] px-6 rounded-full bg-[#ffffff] text-[#000000] border border-black text-sm font-semibold inline-flex items-center justify-center gap-2 hover:bg-[#e9e9e9] disabled:opacity-55 cursor-pointer"
                    >
                      {isBuilding && buildMode === "llm" && (
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      )}
                      Build + refine (LLM)
                    </button>
                  </div>
                </form>

                {/* Right: Generated Prompt Output */}
                <div
                  className={cn(
                    "p-5 sm:p-8 flex flex-col gap-5 border-t lg:border-t-0 border-black transition-colors",
                    result ? "bg-[#e9ccff]" : "bg-[#dceeff]"
                  )}
                >
                  {isBuilding ? (
                    <div
                      className="space-y-4 py-2"
                      aria-live="polite"
                      aria-busy="true"
                    >
                      <p className="text-sm font-semibold text-[#000000]">
                        {buildMode === "llm"
                          ? "Building and refining prompt..."
                          : "Assembling structured prompt..."}
                      </p>
                      <div className="slush-skeleton h-8 w-48 rounded-full bg-[#ffffff]" />
                      <div className="slush-skeleton h-4 w-full rounded-full bg-[#ffffff]" />
                      <div className="slush-skeleton h-4 w-5/6 rounded-full bg-[#ffffff]" />
                      <div className="slush-skeleton h-72 w-full rounded-[20px] bg-[#ffffff]" />
                    </div>
                  ) : !result ? (
                    <div className="h-full min-h-[320px] flex flex-col items-center justify-center text-center px-4 py-12 space-y-4">
                      <span className="h-12 w-12 rounded-full bg-[#ffffff] border border-black inline-flex items-center justify-center">
                        <Hammer
                          className="h-5 w-5 text-[#000000]"
                          aria-hidden="true"
                        />
                      </span>
                      <div className="space-y-2 max-w-sm">
                        <h2 className="text-lg font-bold text-[#000000]">
                          No prompt generated yet
                        </h2>
                        <p className="text-sm text-[#000000] leading-relaxed">
                          Enter an objective and select{" "}
                          <span className="font-semibold">
                            Build prompt (no LLM)
                          </span>{" "}
                          to assemble a structured, lint-checked draft here.
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={loadExample}
                        className="slush-ghost min-h-[44px] px-5 rounded-full bg-[#ffffff] text-[#000000] border border-black text-sm font-semibold hover:bg-[#e9e9e9] cursor-pointer"
                      >
                        Try the example ticket triage
                      </button>
                    </div>
                  ) : (
                    <>
                      <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-black">
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="text-lg font-bold tracking-tight text-[#000000]">
                            Generated prompt
                          </h2>
                          <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#ffd731] text-[#000000] text-xs font-bold font-mono tabular-nums">
                            Lint {result.lint_report.structural_score}/100
                          </span>
                          <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#ffffff] text-[#000000] text-xs font-bold font-mono tabular-nums">
                            ~{result.estimated_tokens} tok
                          </span>
                        </div>

                        <button
                          type="button"
                          onClick={handleCopy}
                          className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-sm font-semibold inline-flex items-center gap-2 hover:bg-[#e9e9e9] cursor-pointer"
                        >
                          {copied ? (
                            <Check className="h-4 w-4" aria-hidden="true" />
                          ) : (
                            <Copy className="h-4 w-4" aria-hidden="true" />
                          )}
                          {copied ? "Copied" : "Copy prompt"}
                        </button>
                      </div>

                      <pre className="w-full p-5 rounded-[20px] border border-black bg-[#ffffff] text-sm font-mono leading-relaxed whitespace-pre-wrap break-words max-h-[620px] overflow-y-auto text-[#000000]">
                        {result.prompt}
                      </pre>

                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <button
                          type="button"
                          onClick={handleTestInWorkbench}
                          className="slush-cta min-h-[44px] px-4 rounded-full bg-[#000000] text-[#ffffff] border border-black text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                        >
                          <ArrowUpRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Test in Workbench</span>
                        </button>
                        <button
                          type="button"
                          onClick={handleDownloadMd}
                          className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                        >
                          <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Download .md</span>
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            handleCopyText(
                              buildSkillStub({
                                name: objective.trim() || "built-prompt-skill",
                                description:
                                  objective.trim() ||
                                  "Prompt built with Prompt Master Builder.",
                                prompt: result.prompt,
                              }),
                              "SKILL.md"
                            )
                          }
                          className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                        >
                          <FileCode2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Copy SKILL.md</span>
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            handleCopyText(
                              buildCliCommand("lint", {
                                prompt: result.prompt,
                                objective: objective.trim() || undefined,
                              }),
                              "CLI command"
                            )
                          }
                          className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                        >
                          <Terminal className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Copy CLI</span>
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            handleCopyText(
                              buildMcpPayload("lint_prompt", {
                                prompt: result.prompt,
                                objective: objective.trim() || undefined,
                              }),
                              "MCP JSON"
                            )
                          }
                          className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                        >
                          <Braces className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>Copy MCP JSON</span>
                        </button>
                      </div>

                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <span
                          className={cn(
                            "slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black text-xs font-bold font-mono tabular-nums",
                            result.lint_report.issue_count === 0
                              ? "bg-[#000000] text-[#ffffff]"
                              : "bg-[#fb4903] text-[#000000]"
                          )}
                        >
                          {result.lint_report.issue_count} issues
                        </span>
                        <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#ffffff] text-[#000000] text-xs font-bold font-mono tabular-nums">
                          {result.lint_report.recommendation_count} recs
                        </span>
                        <span className="text-xs text-[#000000] ml-1">
                          Sections:{" "}
                          <span className="font-semibold">
                            {result.sections_included.join(", ")}
                          </span>
                        </span>
                      </div>
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}
