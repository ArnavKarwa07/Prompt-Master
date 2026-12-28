"use client";

import { useState, useRef, useEffect } from "react";
import { useUser } from "@clerk/nextjs";
import {
  Loader2,
  Send,
  Sparkles,
  Upload as UploadIcon,
  AlertCircle,
} from "lucide-react";
import {
  api,
  SUPPORTED_FILE_ACCEPT,
  type OptimizeRequest,
  type OptimizeResponse,
} from "@/lib/api";
import { AgentSelector } from "@/components/agent-selector";
import { ScoreIndicator } from "@/components/score-indicator";
import { ResultPanel } from "@/components/result-panel";
import { middleTruncateFilename } from "@/lib/format";
import { toast } from "sonner";

type AgentType = "auto" | "coding" | "creative" | "analyst" | "general";

interface PromptOptimizerProps {
  projectId?: string;
  onResult?: (result: OptimizeResponse) => void;
  onFileUploaded?: () => void;
}

export function PromptOptimizer({
  projectId,
  onResult,
  onFileUploaded,
}: PromptOptimizerProps) {
  const [prompt, setPrompt] = useState("");
  const [goal, setGoal] = useState("");
  const [goalError, setGoalError] = useState<string | null>(null);
  const [promptError, setPromptError] = useState<string | null>(null);
  const [selectedAgent, setSelectedAgent] = useState<AgentType>("auto");
  const [isLoading, setIsLoading] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [result, setResult] = useState<OptimizeResponse | null>(null);
  const headerFileInputRef = useRef<HTMLInputElement>(null);
  const reqIdRef = useRef(0);
  const abortControllerRef = useRef<AbortController | null>(null);
  const { isSignedIn, isLoaded } = useUser();

  const prevProjectIdRef = useRef(projectId);

  useEffect(() => {
    if (prevProjectIdRef.current === projectId) return;
    prevProjectIdRef.current = projectId;
    const reqId = ++reqIdRef.current;
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    queueMicrotask(() => {
      if (reqId !== reqIdRef.current) return;
      setIsLoading(false);
      setResult(null);
    });
  }, [projectId]);

  useEffect(() => {
    return () => {
      reqIdRef.current += 1;
      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
    };
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const trimmedGoal = goal.trim();
    const trimmedPrompt = prompt.trim();
    let hasError = false;

    if (!trimmedGoal) {
      setGoalError("Tell us what you want this prompt to achieve.");
      hasError = true;
    } else {
      setGoalError(null);
    }

    if (!trimmedPrompt) {
      setPromptError("Paste or write the prompt you want to improve.");
      hasError = true;
    } else {
      setPromptError(null);
    }

    if (hasError) {
      return;
    }

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    const reqId = ++reqIdRef.current;

    setIsLoading(true);
    setResult(null);

    try {
      const request: OptimizeRequest = {
        prompt: trimmedPrompt,
        goal: trimmedGoal,
        force_agent: selectedAgent === "auto" ? null : selectedAgent,
        project_id: projectId || null,
      };

      const response = await api.optimizePrompt(request, controller.signal);
      if (reqId !== reqIdRef.current) return;
      setResult(response);
      onResult?.(response);

      if (response.error) {
        toast.warning(response.error);
      } else {
        toast.success("Prompt optimized successfully!");
      }
    } catch (err) {
      if (reqId !== reqIdRef.current) return;
      if (err instanceof DOMException && err.name === "AbortError") return;
      console.error("[PromptOptimizer] Error:", err);
      toast.error(
        err instanceof Error
          ? err.message
          : "We couldn't optimize that prompt. Please try again."
      );
    } finally {
      if (reqId === reqIdRef.current) {
        setIsLoading(false);
      }
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
      }
    }
  };

  const handleClear = () => {
    reqIdRef.current += 1;
    abortControllerRef.current?.abort();
    abortControllerRef.current = null;
    setIsLoading(false);
    setPrompt("");
    setGoal("");
    setGoalError(null);
    setPromptError(null);
    setSelectedAgent("auto");
    setResult(null);
  };

  const triggerHeaderUpload = () => {
    if (!isSignedIn) {
      toast.error("Sign in to upload context files.");
      return;
    }
    if (!projectId) {
      toast.error("Select a project first in the Projects tab to attach context files.");
      return;
    }
    headerFileInputRef.current?.click();
  };

  const handleHeaderFileChange = async (
    e: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!projectId) {
      toast.error("Select a project first to attach context files.");
      e.target.value = "";
      return;
    }

    setIsUploading(true);
    try {
      const res = await api.uploadContextFile(projectId, file);
      const safeName = middleTruncateFilename(res.filename, 28);
      if (res.status === "indexed") {
        toast.success(`${safeName} indexed (${res.vectors_stored} vector chunks)`);
      } else if (res.status === "stored_embedding_failed") {
        toast.warning(
          `${safeName} uploaded. Embeddings failed, so TF-IDF fallback is active.`
        );
      } else {
        toast.success(`${safeName} uploaded. TF-IDF retrieval is active.`);
      }
      onFileUploaded?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setIsUploading(false);
      e.target.value = "";
    }
  };

  return (
    <div className="w-full">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 lg:gap-6 items-start">
        {/* Left Column — Input Form */}
        <div className="space-y-5">
          <div className="slush-card-lg bg-white border border-black rounded-[28px] p-5 sm:p-7 space-y-5">
            <div className="flex items-start justify-between gap-3 flex-wrap">
              <div className="flex items-center gap-3 min-w-0">
                <span className="w-11 h-11 rounded-2xl border border-black bg-[#ffd731] flex items-center justify-center shrink-0">
                  <Sparkles className="h-5 w-5 text-black" aria-hidden="true" />
                </span>
                <div className="min-w-0">
                  <h2 className="text-lg sm:text-xl font-bold text-black leading-tight">
                    Optimize Your Prompt
                  </h2>
                  <p className="text-sm text-black/70">
                    Rubric scoring and project-aware rewrites
                  </p>
                </div>
              </div>

              <div className="flex items-center">
                <input
                  ref={headerFileInputRef}
                  id="prompt-header-upload"
                  type="file"
                  aria-label="Upload context file for active project"
                  className="hidden"
                  accept={SUPPORTED_FILE_ACCEPT}
                  onChange={handleHeaderFileChange}
                />
                <button
                  type="button"
                  onClick={triggerHeaderUpload}
                  disabled={!isLoaded || !isSignedIn || isUploading}
                  title={
                    !isSignedIn
                      ? "Sign in to upload context files"
                      : !projectId
                      ? "Select a project in the Projects tab first"
                      : "Upload a context file to the active project"
                  }
                  className="slush-ghost min-h-[44px] inline-flex items-center gap-2 rounded-full border border-black bg-white px-4 text-xs sm:text-sm font-semibold text-black hover:bg-[#e9e9e9] disabled:opacity-55 transition-colors whitespace-nowrap cursor-pointer"
                >
                  {isUploading ? (
                    <Loader2
                      className="h-4 w-4 animate-spin shrink-0"
                      aria-hidden="true"
                    />
                  ) : (
                    <UploadIcon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  )}
                  <span>
                    {!isSignedIn
                      ? "Sign in to upload"
                      : isUploading
                      ? "Uploading..."
                      : "Add Context"}
                  </span>
                </button>
              </div>
            </div>

            <form
              onSubmit={handleSubmit}
              noValidate
              className="space-y-5"
            >
              {/* Goal Input */}
              <div className="space-y-1.5">
                <label
                  htmlFor="optimizer-goal"
                  className="block text-sm font-semibold text-black"
                >
                  What do you want to achieve?
                </label>
                <input
                  id="optimizer-goal"
                  type="text"
                  placeholder="e.g., Generate a Python function to parse JSON safely"
                  value={goal}
                  maxLength={1000}
                  onChange={(e) => {
                    setGoal(e.target.value);
                    if (goalError && e.target.value.trim()) {
                      setGoalError(null);
                    }
                  }}
                  disabled={isLoading}
                  aria-invalid={goalError ? true : undefined}
                  aria-describedby={goalError ? "optimizer-goal-error" : undefined}
                  className="slush-field w-full min-h-[44px] rounded-full border border-black bg-white px-4 py-2.5 text-base text-black focus-visible:outline-2 focus-visible:outline-black focus-visible:outline-offset-2 disabled:opacity-60"
                />
                {goalError && (
                  <p
                    id="optimizer-goal-error"
                    role="alert"
                    className="flex items-center gap-2 text-xs font-semibold text-black pt-0.5"
                  >
                    <span className="inline-flex items-center justify-center w-5 h-5 rounded-full border border-black bg-[#fb4903] shrink-0">
                      <AlertCircle
                        className="w-3.5 h-3.5 text-black"
                        aria-hidden="true"
                      />
                    </span>
                    <span>{goalError}</span>
                  </p>
                )}
              </div>

              {/* Prompt Input */}
              <div className="space-y-1.5">
                <label
                  htmlFor="optimizer-prompt"
                  className="block text-sm font-semibold text-black"
                >
                  Your Prompt
                </label>
                <textarea
                  id="optimizer-prompt"
                  placeholder="Enter the prompt you want to optimize..."
                  value={prompt}
                  maxLength={10000}
                  onChange={(e) => {
                    setPrompt(e.target.value);
                    if (promptError && e.target.value.trim()) {
                      setPromptError(null);
                    }
                  }}
                  disabled={isLoading}
                  aria-invalid={promptError ? true : undefined}
                  aria-describedby={
                    promptError ? "optimizer-prompt-error" : "optimizer-prompt-hint"
                  }
                  className="slush-field w-full min-h-44 rounded-[22px] border border-black bg-white px-4 py-3 text-base text-black resize-y focus-visible:outline-2 focus-visible:outline-black focus-visible:outline-offset-2 disabled:opacity-60"
                />
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <p
                    id="optimizer-prompt-hint"
                    className="text-xs font-medium text-black/65 tabular-nums"
                  >
                    {prompt.length.toLocaleString()} / 10,000 characters
                  </p>
                  {prompt.trim().length > 0 && goal.trim().length > 0 && (
                    <span className="slush-badge inline-flex items-center rounded-full border border-black bg-[#ffd731] px-2.5 py-0.5 text-xs font-bold text-black">
                      Ready
                    </span>
                  )}
                </div>
                {promptError && (
                  <p
                    id="optimizer-prompt-error"
                    role="alert"
                    className="flex items-center gap-2 text-xs font-semibold text-black pt-0.5"
                  >
                    <span className="inline-flex items-center justify-center w-5 h-5 rounded-full border border-black bg-[#fb4903] shrink-0">
                      <AlertCircle
                        className="w-3.5 h-3.5 text-black"
                        aria-hidden="true"
                      />
                    </span>
                    <span>{promptError}</span>
                  </p>
                )}
              </div>

              {/* Agent Selection */}
              <AgentSelector
                value={selectedAgent}
                onChange={setSelectedAgent}
                disabled={isLoading}
              />

              {/* Action Buttons */}
              <div className="flex flex-col xs:flex-row gap-3 pt-1">
                <button
                  type="submit"
                  disabled={isLoading}
                  className="slush-cta flex-1 min-h-[48px] inline-flex items-center justify-center gap-2 rounded-full border border-black bg-black px-6 py-3 text-sm sm:text-base font-semibold text-white hover:bg-black/85 disabled:opacity-55 transition-colors whitespace-nowrap cursor-pointer"
                >
                  {isLoading ? (
                    <>
                      <Loader2
                        className="h-4 w-4 animate-spin shrink-0"
                        aria-hidden="true"
                      />
                      <span>Optimizing...</span>
                    </>
                  ) : (
                    <>
                      <Send className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>Optimize Prompt</span>
                    </>
                  )}
                </button>
                <button
                  type="button"
                  onClick={handleClear}
                  disabled={isLoading}
                  className="slush-ghost min-h-[48px] inline-flex items-center justify-center rounded-full border border-black bg-white px-6 py-3 text-sm sm:text-base font-semibold text-black hover:bg-[#e9e9e9] disabled:opacity-55 transition-colors whitespace-nowrap cursor-pointer"
                >
                  Clear
                </button>
              </div>
            </form>
          </div>

          {/* Score Sticker Card */}
          {result && !result.error && (
            <div className="slush-card bg-white border border-black rounded-[28px] p-6 flex flex-col items-center">
              <ScoreIndicator score={result.score} size="lg" />
            </div>
          )}
        </div>

        {/* Right Column — Results / Loading Skeleton / Empty */}
        <div className="min-h-80">
          {isLoading ? (
            <div
              className="slush-card-lg bg-[#dceeff] border border-black rounded-[28px] p-5 sm:p-7 space-y-5"
              role="status"
              aria-live="polite"
              aria-label="Analyzing your prompt"
            >
              <div className="space-y-1">
                <p className="text-base font-bold text-black">
                  Analyzing your prompt...
                </p>
                <p className="text-sm text-black/70">
                  Routing to the best expert agent and scoring your rubric.
                </p>
              </div>
              <div className="flex gap-2">
                <div className="slush-skeleton h-8 w-28 rounded-full bg-[#e9e9e9] border border-black/15" />
                <div className="slush-skeleton h-8 w-24 rounded-full bg-[#e9e9e9] border border-black/15" />
              </div>
              <div className="slush-card bg-white border border-black rounded-[24px] p-5 space-y-3">
                <div className="slush-skeleton h-9 w-44 rounded-full bg-[#e9e9e9]" />
                <div className="slush-skeleton h-4 w-full rounded-full bg-[#e9e9e9]" />
                <div className="slush-skeleton h-4 w-11/12 rounded-full bg-[#e9e9e9]" />
                <div className="slush-skeleton h-4 w-4/5 rounded-full bg-[#e9e9e9]" />
                <div className="slush-skeleton h-4 w-3/4 rounded-full bg-[#e9e9e9]" />
              </div>
              <div className="slush-card bg-white border border-black rounded-[24px] p-5 space-y-3">
                <div className="slush-skeleton h-4 w-36 rounded-full bg-[#e9e9e9]" />
                <div className="slush-skeleton h-3 w-full rounded-full bg-[#e9e9e9]" />
                <div className="slush-skeleton h-3 w-5/6 rounded-full bg-[#e9e9e9]" />
              </div>
            </div>
          ) : result ? (
            <div className="slush-card-lg bg-[#dceeff] border border-black rounded-[28px] p-4 sm:p-6">
              <ResultPanel result={result} />
            </div>
          ) : (
            <div className="slush-card-lg bg-[#dceeff] border border-black rounded-[28px] p-8 sm:p-10 min-h-80 flex flex-col items-center justify-center text-center gap-4">
              <span className="w-16 h-16 rounded-full border border-black bg-white flex items-center justify-center">
                <Sparkles className="w-8 h-8 text-black" aria-hidden="true" />
              </span>
              <div className="space-y-1.5 max-w-sm">
                <h3 className="text-xl font-bold text-black">
                  Ready to optimize?
                </h3>
                <p className="text-sm text-black/75 leading-relaxed">
                  Add your goal and prompt on the left to get a rubric score,
                  expert feedback, and a rewritten version grounded in your
                  project files.
                </p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
