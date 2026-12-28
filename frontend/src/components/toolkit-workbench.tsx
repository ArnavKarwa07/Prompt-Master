"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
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
  Share2,
  History,
  Trash2,
  Scale,
  Hammer,
  Download,
  Terminal,
  FileCode2,
  Braces,
} from "lucide-react";
import {
  api,
  type EvaluationResult,
  type ImprovePromptResult,
  type LintReport,
  type ToolkitStatus,
} from "@/lib/api";
import { estimateTokens, lintPromptLocal } from "@/lib/local-linter";
import {
  clearGuestHistory,
  consumeHandoff,
  decodeShareState,
  encodeShareState,
  loadGuestHistory,
  saveGuestHistoryItem,
  setHandoff,
  type GuestHistoryItem,
} from "@/lib/workspace-handoff";
import {
  buildCliCommand,
  buildMcpPayload,
  buildSkillStub,
  downloadTextFile,
  formatPromptAsJson,
  formatPromptAsMarkdown,
} from "@/lib/export-utils";
import { computeLineDiff } from "@/lib/diff-utils";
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

const RUBRIC_IDS = new Set(RUBRICS.map((r) => r.id));

function formatFriendlyError(err: unknown, fallback: string): string {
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

function formatHistoryTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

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
  const router = useRouter();
  const [prompt, setPrompt] = useState("");
  const [objective, setObjective] = useState("");
  const [rubricId, setRubricId] = useState("general");
  const [promptError, setPromptError] = useState<string | null>(null);
  const [activeAction, setActiveAction] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<InspectorTab>("findings");
  const [lintReport, setLintReport] = useState<LintReport | null>(null);
  const [lintSource, setLintSource] = useState<"local" | "server" | null>(null);
  const [evalResult, setEvalResult] = useState<EvaluationResult | null>(null);
  const [improveResult, setImproveResult] =
    useState<ImprovePromptResult | null>(null);
  const [toolkitStatus, setToolkitStatus] = useState<ToolkitStatus | null>(null);
  const [showDiff, setShowDiff] = useState(false);
  const [copied, setCopied] = useState(false);
  const [guestHistory, setGuestHistory] = useState<GuestHistoryItem[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [showExports, setShowExports] = useState(false);
  const [liveScore, setLiveScore] = useState<{
    score: number;
    issues: number;
  } | null>(null);
  const reqIdRef = useRef(0);
  const serverSnapshotRef = useRef<{ eval?: string; improve?: string }>({});
  const tabRefs = useRef<Partial<Record<InspectorTab, HTMLButtonElement | null>>>(
    {}
  );

  const currentSnapshot = `${rubricId}\0${objective.trim()}\0${prompt}`;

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

    const applyIncoming = (
      incoming: NonNullable<ReturnType<typeof decodeShareState>>,
      fromShareHash: boolean
    ) => {
      reqIdRef.current += 1;
      setActiveAction(null);
      setEvalResult(null);
      setImproveResult(null);
      setShowDiff(false);
      serverSnapshotRef.current = {};

      const nextPrompt = incoming.prompt ?? "";
      const nextObjective = incoming.objective ?? "";
      const nextRubric =
        incoming.rubricId && RUBRIC_IDS.has(incoming.rubricId)
          ? incoming.rubricId
          : "general";

      setPrompt(nextPrompt);
      setObjective(nextObjective);
      if (incoming.rubricId && RUBRIC_IDS.has(incoming.rubricId)) {
        setRubricId(nextRubric);
      }
      setPromptError(null);
      if (nextPrompt.trim()) {
        const localReport = lintPromptLocal({
          prompt: nextPrompt,
          objective: nextObjective.trim() || undefined,
          task_type: nextRubric,
        });
        setLintReport(localReport);
        setLintSource("local");
        setActiveTab("findings");
      } else {
        setLintReport(null);
        setLintSource(null);
      }
      if (fromShareHash) {
        toast.info("Loaded shared prompt from link.");
      }
    };

    const handleHashChange = () => {
      if (!active) return;
      const fromHash = decodeShareState(window.location.hash);
      if (fromHash) {
        applyIncoming(fromHash, true);
      }
    };

    queueMicrotask(() => {
      if (!active) return;
      setGuestHistory(loadGuestHistory());

      const fromHash = decodeShareState(window.location.hash);
      const incoming = fromHash ?? consumeHandoff("workbench");
      if (!incoming) return;
      applyIncoming(incoming, Boolean(fromHash));
    });

    window.addEventListener("hashchange", handleHashChange);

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
      window.removeEventListener("hashchange", handleHashChange);
    };
  }, []);

  // Debounced 0ms offline live local lint score pill as the user types
  useEffect(() => {
    const trimmed = prompt.trim();
    if (!trimmed) {
      const clearTimer = setTimeout(() => setLiveScore(null), 0);
      return () => clearTimeout(clearTimer);
    }
    const timer = setTimeout(() => {
      const report = lintPromptLocal({
        prompt,
        objective: objective.trim() || undefined,
        task_type: rubricId,
      });
      setLiveScore({
        score: report.structural_score,
        issues: report.issue_count,
      });
    }, 300);
    return () => clearTimeout(timer);
  }, [prompt, objective, rubricId]);

  const ensurePrompt = (): boolean => {
    if (!prompt.trim()) {
      setPromptError("Paste or type a prompt above before running checks.");
      document.getElementById("wb-prompt")?.focus();
      return false;
    }
    setPromptError(null);
    return true;
  };

  const runLint = () => {
    if (!ensurePrompt()) return;
    reqIdRef.current += 1;
    setActiveAction(null);
    if (serverSnapshotRef.current.eval !== currentSnapshot) {
      setEvalResult(null);
      serverSnapshotRef.current.eval = undefined;
    }
    if (serverSnapshotRef.current.improve !== currentSnapshot) {
      setImproveResult(null);
      setShowDiff(false);
      serverSnapshotRef.current.improve = undefined;
    }
    const report = lintPromptLocal({
      prompt,
      objective: objective.trim() || undefined,
      task_type: rubricId,
    });
    setLintReport(report);
    setLintSource("local");
    setActiveTab("findings");
    setGuestHistory(
      saveGuestHistoryItem({
        prompt,
        objective: objective.trim() || undefined,
        score: report.structural_score,
        mode: "lint",
      })
    );
  };

  const handleEditorKeyDown = (
    e: React.KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>
  ) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      runLint();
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
      serverSnapshotRef.current.eval = currentSnapshot;
      setEvalResult(res);
      setLintReport(res.lint_report);
      setLintSource("server");
      setActiveTab("evaluation");
      setGuestHistory(
        saveGuestHistoryItem({
          prompt,
          objective: objective.trim() || undefined,
          score: res.model_score ?? res.structural_score,
          mode: "evaluate",
        })
      );
      if (res.warning) {
        toast.info(res.warning, { duration: 6500 });
      }
    } catch (err) {
      if (reqId !== reqIdRef.current) return;
      toast.error(
        formatFriendlyError(err, "Could not evaluate this prompt right now.")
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
      serverSnapshotRef.current.improve = currentSnapshot;
      setImproveResult(res);
      setLintReport(res.optimized_lint);
      setLintSource("server");
      setShowDiff(false);
      setActiveTab("revision");
      setGuestHistory(
        saveGuestHistoryItem({
          prompt,
          objective: objective.trim() || undefined,
          optimizedPrompt: res.optimized_prompt,
          score: res.optimized_lint.structural_score,
          mode: "improve",
        })
      );
      toast.success(`Revised using ${res.provider} / ${res.model}`);
    } catch (err) {
      if (reqId !== reqIdRef.current) return;
      toast.error(
        formatFriendlyError(
          err,
          "Could not generate a revision right now. Try again shortly."
        ),
        { duration: 7000 }
      );
    } finally {
      if (reqId === reqIdRef.current) {
        setActiveAction(null);
      }
    }
  };

  const handleCopy = async (text: string, label?: string) => {
    try {
      await navigator.clipboard.writeText(text);
      if (!label) {
        setCopied(true);
        setTimeout(() => setCopied(false), 1800);
      }
      toast.success(label ? `${label} copied to clipboard.` : "Copied to clipboard.");
    } catch {
      toast.error("Copy failed. Select the text and copy manually.");
    }
  };

  const handleShare = async () => {
    if (!prompt.trim() && !objective.trim()) {
      toast.error("Add a prompt or objective before sharing.");
      return;
    }
    const hash = encodeShareState({
      prompt: prompt || undefined,
      objective: objective.trim() || undefined,
      rubricId,
      source: "workbench",
    });
    if (!hash) {
      toast.error("This prompt is too large for a shareable link.");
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

  const handleSendToCompare = () => {
    setHandoff("compare", {
      candidateA: prompt,
      candidateB: improveResult?.optimized_prompt || "",
      objective: objective.trim() || undefined,
      rubricId,
      source: "workbench",
    });
    router.push("/compare");
  };

  const handleOpenInBuilder = () => {
    setHandoff("builder", {
      objective: objective.trim() || undefined,
      prompt: prompt || undefined,
      taskType: rubricId,
      source: "workbench",
    });
    router.push("/builder");
  };

  const handleRestoreHistory = (item: GuestHistoryItem) => {
    reqIdRef.current += 1;
    setActiveAction(null);
    setEvalResult(null);
    setImproveResult(null);
    setShowDiff(false);
    serverSnapshotRef.current = {};
    setPrompt(item.prompt);
    setObjective(item.objective || "");
    setPromptError(null);
    const report = lintPromptLocal({
      prompt: item.prompt,
      objective: item.objective,
      task_type: rubricId,
    });
    setLintReport(report);
    setLintSource("local");
    setActiveTab("findings");
    setShowHistory(false);
    toast.info("Restored prompt from recent history.");
  };

  const handleClearHistory = () => {
    clearGuestHistory();
    setGuestHistory([]);
    setShowHistory(false);
    toast.success("Recent history cleared.");
  };

  const handleClear = () => {
    reqIdRef.current += 1;
    setActiveAction(null);
    setPrompt("");
    setObjective("");
    setPromptError(null);
    setLintReport(null);
    setLintSource(null);
    setEvalResult(null);
    setImproveResult(null);
    setShowDiff(false);
    setShowExports(false);
    setLiveScore(null);
    serverSnapshotRef.current = {};
    setActiveTab("findings");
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

  const exportPromptText = improveResult?.optimized_prompt || prompt;
  const exportNotes = improveResult?.changes_made?.length
    ? improveResult.changes_made
    : undefined;
  const exportScore =
    lintReport?.structural_score ??
    evalResult?.model_score ??
    evalResult?.structural_score ??
    null;

  const handleDownloadMd = () => {
    if (!exportPromptText.trim()) return;
    const md = formatPromptAsMarkdown({
      title: objective.trim() || "Prompt Master Export",
      prompt: improveResult ? improveResult.original_prompt : prompt,
      optimizedPrompt: improveResult?.optimized_prompt,
      objective: objective.trim() || undefined,
      taskType: rubricId,
      score: exportScore,
      estimatedTokens: lintReport?.estimated_tokens ?? null,
      notes: exportNotes,
    });
    const ok = downloadTextFile(
      "prompt-export.md",
      md,
      "text/markdown;charset=utf-8"
    );
    if (ok) toast.success("Markdown downloaded.");
  };

  const handleDownloadJson = () => {
    if (!exportPromptText.trim()) return;
    const json = formatPromptAsJson({
      title: objective.trim() || "Prompt Master Export",
      prompt: improveResult ? improveResult.original_prompt : prompt,
      optimizedPrompt: improveResult?.optimized_prompt,
      objective: objective.trim() || undefined,
      taskType: rubricId,
      score: exportScore,
      estimatedTokens: lintReport?.estimated_tokens ?? null,
      notes: exportNotes,
    });
    const ok = downloadTextFile(
      "prompt-export.json",
      json,
      "application/json;charset=utf-8"
    );
    if (ok) toast.success("JSON downloaded.");
  };

  const diffLines =
    showDiff && improveResult
      ? computeLineDiff(
          improveResult.original_prompt,
          improveResult.optimized_prompt
        )
      : [];

  const isBusy = activeAction !== null;
  const wordCount = prompt.trim() ? prompt.trim().split(/\s+/).length : 0;
  const estTokens = estimateTokens(prompt.trim());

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
                  ? "AI Ready"
                  : "Instant mode"}
              </span>
            </Link>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {guestHistory.length > 0 && (
            <button
              type="button"
              onClick={() => setShowHistory((open) => !open)}
              aria-expanded={showHistory}
              className={cn(
                "slush-ghost px-4 text-[0.75rem] uppercase cursor-pointer",
                showHistory && "bg-[#e9ccff]"
              )}
            >
              <History className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Recent ({guestHistory.length})</span>
            </button>
          )}
          <button
            type="button"
            onClick={handleShare}
            className="slush-ghost px-4 text-[0.75rem] uppercase cursor-pointer"
          >
            <Share2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Share</span>
          </button>
          <Link
            href="/dashboard"
            className="slush-ghost px-4 text-[0.75rem] uppercase"
          >
            <FolderOpen className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Projects &amp; Files</span>
            <ArrowRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          </Link>
        </div>
      </div>

      {/* Collapsible Guest Recent History Drawer */}
      {showHistory && guestHistory.length > 0 && (
        <div className="px-5 sm:px-8 py-4 border-b border-black bg-[#e9ccff] space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[0.75rem] font-bold uppercase tracking-[0.04em] text-[#000000]">
              Recent runs (stored on this device)
            </span>
            <button
              type="button"
              onClick={handleClearHistory}
              className="slush-ghost min-h-[44px] px-4 text-[0.75rem] uppercase cursor-pointer"
            >
              <Trash2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Clear</span>
            </button>
          </div>
          <ul className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 max-h-56 overflow-y-auto pr-1">
            {guestHistory.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => handleRestoreHistory(item)}
                  className="w-full min-h-[44px] text-left rounded-[16px] border border-black bg-[#ffffff] hover:bg-[#e9e9e9] transition-colors px-3.5 py-2.5 flex flex-col gap-1 cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-[0.75rem] font-bold uppercase tracking-[0.02em] text-[#000000]">
                      <span>{item.mode || "run"}</span>
                      {typeof item.score === "number" && (
                        <span className="rounded-full border border-black bg-[#ffd731] px-2 py-0.5 font-mono tabular-nums text-[0.7rem]">
                          {Math.round(item.score)}
                        </span>
                      )}
                    </span>
                    <span className="text-[0.7rem] font-mono text-[#000000]/75 shrink-0">
                      {formatHistoryTime(item.createdAt)}
                    </span>
                  </div>
                  <p className="text-tier-caption text-[#000000] line-clamp-2 break-words">
                    {item.objective?.trim() || item.prompt.trim()}
                  </p>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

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
                maxLength={2000}
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                onKeyDown={handleEditorKeyDown}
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
              maxLength={50000}
              value={prompt}
              onChange={(e) => {
                setPrompt(e.target.value);
                if (promptError && e.target.value.trim()) setPromptError(null);
              }}
              onKeyDown={handleEditorKeyDown}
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
              <div className="flex flex-wrap items-center gap-2">
                <span>
                  {wordCount} words · ~{estTokens} est. tokens
                </span>
                {liveScore !== null && (
                  <span
                    className={cn(
                      "inline-flex items-center gap-1 rounded-full border border-black px-2.5 py-0.5 text-[0.7rem] font-bold text-[#000000] tabular-nums",
                      liveScore.score >= 80
                        ? "bg-[#ffd731]"
                        : liveScore.score >= 60
                        ? "bg-[#e9ccff]"
                        : "bg-[#fb4903]"
                    )}
                    title="Instant offline structural lint score"
                  >
                    Live lint: {liveScore.score}/100
                    {liveScore.issues > 0 && ` · ${liveScore.issues} issue${liveScore.issues === 1 ? "" : "s"}`}
                  </span>
                )}
              </div>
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
          <div className="space-y-2.5 pt-4 border-t border-black">
            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                disabled={isBusy}
                onClick={runLint}
                aria-keyshortcuts="Control+Enter Meta+Enter"
                className="slush-cta px-6 text-tier-small uppercase cursor-pointer"
              >
                <span>Run Lint</span>
                <span className="hidden sm:inline font-mono text-[0.7rem] font-normal opacity-80">
                  ⌘/Ctrl+↵
                </span>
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

            {(prompt.trim() || improveResult) && (
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={handleSendToCompare}
                  className="slush-ghost min-h-[44px] px-4 text-[0.75rem] uppercase cursor-pointer"
                >
                  <Scale className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>Send to Compare</span>
                </button>
                <button
                  type="button"
                  onClick={handleOpenInBuilder}
                  className="slush-ghost min-h-[44px] px-4 text-[0.75rem] uppercase cursor-pointer"
                >
                  <Hammer className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>Open in Builder</span>
                </button>
                <button
                  type="button"
                  onClick={() => setShowExports((open) => !open)}
                  aria-expanded={showExports}
                  className={cn(
                    "slush-ghost min-h-[44px] px-4 text-[0.75rem] uppercase cursor-pointer",
                    showExports && "bg-[#dceeff]"
                  )}
                >
                  <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>Export</span>
                </button>
              </div>
            )}

            {showExports && (prompt.trim() || improveResult) && (
              <div className="flex flex-wrap items-center gap-2 rounded-[20px] border border-black bg-[#dceeff] p-2.5">
                <button
                  type="button"
                  onClick={handleDownloadMd}
                  className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                >
                  <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>.md</span>
                </button>
                <button
                  type="button"
                  onClick={handleDownloadJson}
                  className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                >
                  <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>.json</span>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    handleCopy(
                      buildCliCommand(improveResult ? "improve" : "lint", {
                        prompt: exportPromptText,
                        objective: objective.trim() || undefined,
                        taskType: rubricId,
                      }),
                      "CLI command"
                    )
                  }
                  className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                >
                  <Terminal className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>CLI</span>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    handleCopy(
                      buildSkillStub({
                        name: objective.trim() || `${rubricId}-prompt-skill`,
                        description:
                          objective.trim() ||
                          `Reusable ${rubricId} prompt created in Prompt Master.`,
                        prompt: exportPromptText,
                      }),
                      "SKILL.md"
                    )
                  }
                  className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                >
                  <FileCode2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>SKILL.md</span>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    handleCopy(
                      buildMcpPayload("lint_prompt", {
                        prompt: exportPromptText,
                        objective: objective.trim() || undefined,
                        task_type: rubricId,
                      }),
                      "MCP JSON"
                    )
                  }
                  className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                >
                  <Braces className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>MCP JSON</span>
                </button>
              </div>
            )}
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
            {activeAction !== null && (
              <div
                role="status"
                aria-live="polite"
                aria-busy="true"
                className="slush-card bg-[#ffffff] p-4 space-y-3"
              >
                <div className="flex items-center gap-2.5 text-tier-small font-bold text-[#000000]">
                  <Loader2 className="h-4 w-4 animate-spin shrink-0" aria-hidden="true" />
                  <span>
                    {activeAction === "evaluate"
                      ? "Evaluating prompt against rubric…"
                      : "Generating revised prompt…"}
                  </span>
                </div>
                <div className="slush-skeleton h-3 w-3/4 rounded-full bg-[#e9e9e9]" />
                <div className="slush-skeleton h-3 w-1/2 rounded-full bg-[#e9e9e9]" />
              </div>
            )}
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
                          {lintSource === "local"
                            ? "Checked locally"
                            : "Instant Check · No Tokens"}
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
                      Connect an AI model and click{" "}
                      <strong>Improve (LLM)</strong> to generate a structured
                      revision with an inline diff.
                    </p>
                    <Link
                      href="/integrations#providers"
                      className="slush-cta px-5 text-[0.75rem] uppercase mt-1"
                    >
                      Connect AI model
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
                      <div className="flex flex-wrap items-center gap-2">
                        {improveResult.original_prompt !==
                          improveResult.optimized_prompt && (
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

                    {showDiff ? (
                      <div
                        className="slush-card bg-[#ffffff] overflow-x-auto max-h-80 overflow-y-auto"
                        aria-label="Visual line diff between original and revised prompt"
                      >
                        <table className="w-full border-collapse font-mono text-tier-caption">
                          <tbody>
                            {diffLines.map((line, idx) => {
                              const rowClass =
                                line.type === "added"
                                  ? "bg-[#e6f7ee] text-[#000000]"
                                  : line.type === "removed"
                                  ? "bg-[#ffe9e3] text-[#000000]"
                                  : "bg-[#ffffff] text-[#000000]";
                              const marker =
                                line.type === "added"
                                  ? "+"
                                  : line.type === "removed"
                                  ? "−"
                                  : " ";
                              return (
                                <tr
                                  key={idx}
                                  className={cn(
                                    rowClass,
                                    "border-b border-black/10 last:border-b-0"
                                  )}
                                >
                                  <td className="w-9 select-none px-2 py-0.5 text-right text-[#000000]/60 tabular-nums border-r border-black/15">
                                    {line.oldLine ?? ""}
                                  </td>
                                  <td className="w-9 select-none px-2 py-0.5 text-right text-[#000000]/60 tabular-nums border-r border-black/15">
                                    {line.newLine ?? ""}
                                  </td>
                                  <td
                                    className={cn(
                                      "w-6 select-none px-1.5 py-0.5 text-center font-bold border-r border-black/15",
                                      line.type === "added" && "bg-[#d0f0df]",
                                      line.type === "removed" && "bg-[#ffd4c8]"
                                    )}
                                  >
                                    {marker}
                                  </td>
                                  <td className="px-3 py-0.5 whitespace-pre-wrap break-words">
                                    {line.text || " "}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <pre className="slush-card p-4 bg-[#ffffff] font-mono text-tier-small text-[#000000] whitespace-pre-wrap overflow-x-auto max-h-80">
                        {improveResult.optimized_prompt}
                      </pre>
                    )}

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={handleDownloadMd}
                        className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                      >
                        <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>.md</span>
                      </button>
                      <button
                        type="button"
                        onClick={handleDownloadJson}
                        className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                      >
                        <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>.json</span>
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          handleCopy(
                            buildCliCommand("improve", {
                              prompt: improveResult.optimized_prompt,
                              objective: objective.trim() || undefined,
                              taskType: rubricId,
                            }),
                            "CLI command"
                          )
                        }
                        className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                      >
                        <Terminal className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>CLI</span>
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          handleCopy(
                            buildSkillStub({
                              name: objective.trim() || `${rubricId}-prompt-skill`,
                              description:
                                objective.trim() ||
                                `Revised ${rubricId} prompt from Prompt Master.`,
                              prompt: improveResult.optimized_prompt,
                            }),
                            "SKILL.md"
                          )
                        }
                        className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                      >
                        <FileCode2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>SKILL.md</span>
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          handleCopy(
                            buildMcpPayload("improve_prompt", {
                              prompt: improveResult.optimized_prompt,
                              objective: objective.trim() || undefined,
                              task_type: rubricId,
                            }),
                            "MCP JSON"
                          )
                        }
                        className="slush-ghost min-h-[44px] px-3.5 text-[0.75rem] uppercase cursor-pointer"
                      >
                        <Braces className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>MCP JSON</span>
                      </button>
                    </div>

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
