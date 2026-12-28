"use client";

import { useState, useRef } from "react";
import { useRouter } from "next/navigation";
import {
  Copy,
  Check,
  ChevronDown,
  ChevronUp,
  AlertTriangle,
  FileText,
  Download,
  Scale,
  ArrowUpRight,
} from "lucide-react";
import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";
import type { OptimizeResponse } from "@/lib/api";
import { middleTruncateFilename } from "@/lib/format";
import { setHandoff } from "@/lib/workspace-handoff";
import { downloadTextFile, formatPromptAsMarkdown } from "@/lib/export-utils";
import { toast } from "sonner";

interface ResultPanelProps {
  result: OptimizeResponse;
  className?: string;
}

function formatCriterionLabel(key: string): string {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function formatRetrievalMode(mode?: string | null): string | null {
  switch (mode) {
    case "vector":
      return "Vector RAG";
    case "tfidf_fallback":
      return "TF-IDF Retrieval";
    case "default_tips":
      return "Built-in Tips";
    case "disabled":
      return null;
    default:
      return null;
  }
}

export function ResultPanel({ result, className }: ResultPanelProps) {
  const router = useRouter();
  const [copiedOriginal, setCopiedOriginal] = useState(false);
  const [copiedOptimized, setCopiedOptimized] = useState(false);
  const [showFeedback, setShowFeedback] = useState(true);
  const [showBreakdown, setShowBreakdown] = useState(true);
  const [activeView, setActiveView] = useState<"optimized" | "original">(
    "optimized"
  );
  const optimizedTabRef = useRef<HTMLButtonElement>(null);
  const originalTabRef = useRef<HTMLButtonElement>(null);

  const handleTabKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const order: Array<"optimized" | "original"> = ["optimized", "original"];
    const currentIdx = order.indexOf(activeView);
    let nextView: "optimized" | "original" | null = null;

    if (e.key === "ArrowRight") {
      nextView = order[(currentIdx + 1) % order.length];
    } else if (e.key === "ArrowLeft") {
      nextView = order[(currentIdx - 1 + order.length) % order.length];
    } else if (e.key === "Home") {
      nextView = order[0];
    } else if (e.key === "End") {
      nextView = order[order.length - 1];
    }

    if (nextView) {
      e.preventDefault();
      setActiveView(nextView);
      const nextRef =
        nextView === "optimized" ? optimizedTabRef : originalTabRef;
      nextRef.current?.focus();
    }
  };

  const copyToClipboard = async (
    text: string,
    type: "original" | "optimized"
  ) => {
    try {
      await navigator.clipboard.writeText(text);
      if (type === "original") {
        setCopiedOriginal(true);
        setTimeout(() => setCopiedOriginal(false), 2000);
      } else {
        setCopiedOptimized(true);
        setTimeout(() => setCopiedOptimized(false), 2000);
      }
      toast.success(
        type === "optimized"
          ? "Optimized prompt copied!"
          : "Original prompt copied!"
      );
    } catch {
      toast.error("Could not copy to clipboard. Please select and copy manually.");
    }
  };

  const agentLabels: Record<string, { label: string; bg: string }> = {
    coding: {
      label: "Coding Expert",
      bg: "bg-[#dceeff]",
    },
    creative: {
      label: "Creative Writer",
      bg: "bg-[#e9ccff]",
    },
    analyst: {
      label: "Data Analyst",
      bg: "bg-[#ffd731]",
    },
    general: {
      label: "General Assistant",
      bg: "bg-[#e9e9e9]",
    },
  };

  const agent = agentLabels[result.agent] || agentLabels.general;
  const retrievalLabel = formatRetrievalMode(result.retrieval_mode);
  const breakdownEntries = result.rubric_breakdown
    ? Object.entries(result.rubric_breakdown)
    : [];
  const contextFiles = result.context_files_used || [];

  const isCurrentCopied =
    activeView === "optimized" ? copiedOptimized : copiedOriginal;

  const handleSendToCompare = () => {
    setHandoff("compare", {
      candidateA: result.original_prompt,
      candidateB: result.optimized_prompt,
      objective: result.goal,
      rubricId: result.agent,
      source: "history",
    });
    router.push("/compare");
  };

  const handleOpenInWorkbench = () => {
    setHandoff("workbench", {
      prompt:
        activeView === "optimized"
          ? result.optimized_prompt
          : result.original_prompt,
      objective: result.goal,
      rubricId: result.agent,
      source: "history",
    });
    router.push("/#workbench");
  };

  const handleDownloadMarkdown = () => {
    const md = formatPromptAsMarkdown({
      title: "Prompt Master Optimization",
      prompt: result.original_prompt,
      optimizedPrompt: result.optimized_prompt,
      objective: result.goal,
      taskType: result.agent,
      score: result.score,
      notes: result.feedback ? [result.feedback] : undefined,
    });
    const ok = downloadTextFile(
      "prompt-optimization.md",
      md,
      "text/markdown;charset=utf-8"
    );
    if (ok) toast.success("Markdown downloaded.");
  };

  return (
    <div className={cn("space-y-4", className)}>
      {/* Error Banner (if backend returned a non-fatal error) */}
      {result.error && (
        <div
          role="alert"
          className="rounded-2xl border border-black bg-[#fb4903] p-4 flex items-start gap-2.5 text-sm font-medium text-black"
        >
          <AlertTriangle
            className="h-5 w-5 shrink-0 mt-0.5 text-black"
            aria-hidden="true"
          />
          <span>{result.error}</span>
        </div>
      )}

      {/* Agent, Confidence & Retrieval Sticker Badges */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-xs font-semibold uppercase tracking-wide text-black/70 mr-1">
          Analyzed by
        </span>
        <span
          className={cn(
            "slush-badge inline-flex items-center rounded-full border border-black px-3 py-1 text-xs font-bold text-black whitespace-nowrap",
            agent.bg
          )}
        >
          {agent.label}
        </span>
        <span className="slush-badge inline-flex items-center rounded-full border border-black bg-[#ffd731] px-3 py-1 text-xs font-bold text-black tabular-nums whitespace-nowrap">
          {Math.round(result.routing.confidence * 100)}% confident
        </span>
        {retrievalLabel && (
          <span className="slush-badge inline-flex items-center rounded-full border border-black bg-white px-3 py-1 text-xs font-semibold text-black whitespace-nowrap">
            {retrievalLabel}
          </span>
        )}
      </div>

      {/* Optimized / Original Prompt */}
      <div className="slush-card bg-white border border-black rounded-[24px] p-4 sm:p-5 space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div
            role="tablist"
            aria-label="Prompt version"
            onKeyDown={handleTabKeyDown}
            className="inline-flex items-center gap-1.5"
          >
            <button
              ref={optimizedTabRef}
              id="prompt-tab-optimized"
              type="button"
              role="tab"
              tabIndex={activeView === "optimized" ? 0 : -1}
              aria-selected={activeView === "optimized"}
              aria-controls="prompt-panel-optimized"
              onClick={() => setActiveView("optimized")}
              className={cn(
                "min-h-[44px] px-4 rounded-full border border-black text-xs sm:text-sm font-semibold transition-colors cursor-pointer",
                activeView === "optimized"
                  ? "slush-pill-active bg-black text-white"
                  : "slush-pill bg-white text-black hover:bg-[#e9e9e9]"
              )}
            >
              Optimized
            </button>
            <button
              ref={originalTabRef}
              id="prompt-tab-original"
              type="button"
              role="tab"
              tabIndex={activeView === "original" ? 0 : -1}
              aria-selected={activeView === "original"}
              aria-controls="prompt-panel-original"
              onClick={() => setActiveView("original")}
              className={cn(
                "min-h-[44px] px-4 rounded-full border border-black text-xs sm:text-sm font-semibold transition-colors cursor-pointer",
                activeView === "original"
                  ? "slush-pill-active bg-black text-white"
                  : "slush-pill bg-white text-black hover:bg-[#e9e9e9]"
              )}
            >
              Original
            </button>
          </div>
          <button
            type="button"
            onClick={() =>
              copyToClipboard(
                activeView === "optimized"
                  ? result.optimized_prompt
                  : result.original_prompt,
                activeView
              )
            }
            aria-label={
              activeView === "optimized"
                ? "Copy optimized prompt"
                : "Copy original prompt"
            }
            className="slush-ghost min-h-[44px] inline-flex items-center gap-2 rounded-full border border-black bg-white px-4 text-xs sm:text-sm font-semibold text-black hover:bg-[#e9e9e9] transition-colors cursor-pointer"
          >
            {isCurrentCopied ? (
              <>
                <Check className="w-4 h-4 shrink-0" aria-hidden="true" />
                <span>Copied!</span>
              </>
            ) : (
              <>
                <Copy className="w-4 h-4 shrink-0" aria-hidden="true" />
                <span>Copy</span>
              </>
            )}
          </button>
        </div>
        <div
          id={
            activeView === "optimized"
              ? "prompt-panel-optimized"
              : "prompt-panel-original"
          }
          role="tabpanel"
          aria-labelledby={
            activeView === "optimized"
              ? "prompt-tab-optimized"
              : "prompt-tab-original"
          }
          className="bg-[#dceeff] rounded-[18px] p-4 border border-black overflow-x-auto"
        >
          <p className="text-sm leading-relaxed text-black whitespace-pre-wrap break-words">
            {activeView === "optimized"
              ? result.optimized_prompt
              : result.original_prompt}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <button
            type="button"
            onClick={handleSendToCompare}
            className="slush-ghost min-h-[44px] inline-flex items-center gap-1.5 rounded-full border border-black bg-white px-4 text-xs font-semibold text-black hover:bg-[#e9e9e9] transition-colors cursor-pointer"
          >
            <Scale className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
            <span>Send to Compare</span>
          </button>
          <button
            type="button"
            onClick={handleOpenInWorkbench}
            className="slush-ghost min-h-[44px] inline-flex items-center gap-1.5 rounded-full border border-black bg-white px-4 text-xs font-semibold text-black hover:bg-[#e9e9e9] transition-colors cursor-pointer"
          >
            <ArrowUpRight className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
            <span>Open in Workbench</span>
          </button>
          <button
            type="button"
            onClick={handleDownloadMarkdown}
            className="slush-ghost min-h-[44px] inline-flex items-center gap-1.5 rounded-full border border-black bg-white px-4 text-xs font-semibold text-black hover:bg-[#e9e9e9] transition-colors cursor-pointer"
          >
            <Download className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
            <span>Download .md</span>
          </button>
        </div>
      </div>

      {/* Rubric Breakdown */}
      {breakdownEntries.length > 0 && (
        <div className="slush-card bg-white border border-black rounded-[24px] overflow-hidden">
          <button
            type="button"
            onClick={() => setShowBreakdown(!showBreakdown)}
            aria-expanded={showBreakdown}
            className="w-full min-h-[48px] px-4 sm:px-5 py-3 flex items-center justify-between hover:bg-[#e9e9e9] transition-colors cursor-pointer text-left"
          >
            <span className="text-sm font-bold text-black">
              Rubric Breakdown
            </span>
            {showBreakdown ? (
              <ChevronUp
                className="w-4 h-4 text-black shrink-0"
                aria-hidden="true"
              />
            ) : (
              <ChevronDown
                className="w-4 h-4 text-black shrink-0"
                aria-hidden="true"
              />
            )}
          </button>
          {showBreakdown && (
            <div className="px-4 sm:px-5 pb-4 sm:pb-5 pt-2 border-t border-black/15 space-y-3">
              {breakdownEntries.map(([key, value]) => {
                const maxWeight = result.rubric_weights?.[key] || 20;
                const pct = Math.min(
                  100,
                  Math.max(0, Math.round((value / maxWeight) * 100))
                );
                return (
                  <div key={key} className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs sm:text-sm gap-2">
                      <span className="font-medium text-black">
                        {formatCriterionLabel(key)}
                      </span>
                      <span className="font-bold text-black tabular-nums shrink-0">
                        {value} / {maxWeight}
                      </span>
                    </div>
                    <Progress
                      value={pct}
                      indicatorClassName={
                        pct >= 80
                          ? "bg-black"
                          : pct >= 55
                          ? "bg-[#5c4ade]"
                          : "bg-[#fb4903]"
                      }
                      aria-label={`${formatCriterionLabel(key)} score ${value} out of ${maxWeight}`}
                    />
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Context Files Used */}
      {contextFiles.length > 0 && (
        <div className="slush-card bg-white border border-black rounded-[24px] p-4 sm:p-5 space-y-2.5">
          <div className="text-xs font-bold uppercase tracking-wider text-black/70">
            Project Context Used
          </div>
          <div className="flex flex-wrap gap-2">
            {contextFiles.map((fileName) => (
              <span
                key={fileName}
                title={fileName}
                aria-label={`Context file: ${fileName}`}
                className="slush-badge inline-flex items-center gap-1.5 rounded-full border border-black bg-[#dceeff] px-3 py-1 text-xs font-semibold text-black max-w-full"
              >
                <FileText className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                <span className="truncate">
                  {middleTruncateFilename(fileName, 28)}
                </span>
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Routing Reasoning */}
      <div className="slush-card bg-[#e9ccff] border border-black rounded-[24px] p-4 sm:p-5 space-y-1.5">
        <div className="text-xs font-bold uppercase tracking-wider text-black/75">
          Routing Decision
        </div>
        <p className="text-sm leading-relaxed text-black">
          {result.routing.reasoning}
        </p>
      </div>

      {/* Feedback Section */}
      <div className="slush-card bg-white border border-black rounded-[24px] overflow-hidden">
        <button
          type="button"
          onClick={() => setShowFeedback(!showFeedback)}
          aria-expanded={showFeedback}
          className="w-full min-h-[48px] px-4 sm:px-5 py-3 flex items-center justify-between hover:bg-[#e9e9e9] transition-colors cursor-pointer text-left"
        >
          <span className="text-sm font-bold text-black">Expert Feedback</span>
          {showFeedback ? (
            <ChevronUp
              className="w-4 h-4 text-black shrink-0"
              aria-hidden="true"
            />
          ) : (
            <ChevronDown
              className="w-4 h-4 text-black shrink-0"
              aria-hidden="true"
            />
          )}
        </button>
        {showFeedback && (
          <div className="px-4 sm:px-5 pb-4 sm:pb-5 pt-2 border-t border-black/15">
            <p className="text-sm leading-relaxed text-black/85 whitespace-pre-wrap break-words">
              {result.feedback || "No additional feedback provided."}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
