"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Copy,
  Check,
  Loader2,
  Search,
  AlertCircle,
  ArrowUpRight,
  Scale,
  Download,
  Terminal,
} from "lucide-react";
import { Header } from "@/components/header";
import { Footer } from "@/components/footer";
import {
  api,
  type PromptTemplate,
  type RenderedTemplateResult,
} from "@/lib/api";
import { setHandoff } from "@/lib/workspace-handoff";
import {
  buildCliCommand,
  downloadTextFile,
  formatPromptAsMarkdown,
} from "@/lib/export-utils";
import { toast } from "sonner";
import { cn } from "@/lib/utils";

export default function TemplatesPage() {
  const router = useRouter();
  const [templates, setTemplates] = useState<PromptTemplate[]>([]);
  const [selected, setSelected] = useState<PromptTemplate | null>(null);
  const [filter, setFilter] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [rendered, setRendered] = useState<RenderedTemplateResult | null>(null);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [rendering, setRendering] = useState(false);
  const [copied, setCopied] = useState(false);
  const fetchIdRef = useRef(0);
  const renderIdRef = useRef(0);

  const fetchTemplates = useCallback(() => {
    const reqId = ++fetchIdRef.current;
    setLoading(true);
    setLoadError(null);
    api
      .listTemplates()
      .then((res) => {
        if (reqId !== fetchIdRef.current) return;
        setTemplates(res.templates);
        if (res.templates.length > 0) {
          setSelected(res.templates[0]);
        }
      })
      .catch((err) => {
        if (reqId !== fetchIdRef.current) return;
        const msg =
          err instanceof Error ? err.message : "Failed to load templates";
        setLoadError(msg);
      })
      .finally(() => {
        if (reqId === fetchIdRef.current) {
          setLoading(false);
        }
      });
  }, []);

  useEffect(() => {
    const reqId = ++fetchIdRef.current;
    api
      .listTemplates()
      .then((res) => {
        if (reqId !== fetchIdRef.current) return;
        setTemplates(res.templates);
        if (res.templates.length > 0) {
          setSelected(res.templates[0]);
        }
      })
      .catch((err) => {
        if (reqId !== fetchIdRef.current) return;
        const msg =
          err instanceof Error ? err.message : "Failed to load templates";
        setLoadError(msg);
      })
      .finally(() => {
        if (reqId === fetchIdRef.current) {
          setLoading(false);
        }
      });
    return () => {
      fetchIdRef.current += 1;
      renderIdRef.current += 1;
    };
  }, []);

  const filteredTemplates = templates.filter((t) => {
    const q = filter.trim().toLowerCase();
    if (!q) return true;
    return (
      t.name.toLowerCase().includes(q) ||
      t.description.toLowerCase().includes(q) ||
      t.category.toLowerCase().includes(q)
    );
  });

  const chooseTemplate = (tmpl: PromptTemplate) => {
    renderIdRef.current += 1;
    setRendering(false);
    setSelected(tmpl);
    setValues({});
    setRendered(null);
    setValidationError(null);
  };

  const loadExample = () => {
    if (!selected) return;
    const next: Record<string, string> = {};
    for (const [k, v] of Object.entries(selected.example_variables)) {
      next[k] = typeof v === "string" ? v : JSON.stringify(v);
    }
    setValues(next);
    setValidationError(null);
  };

  const parseVariableValue = (
    spec: PromptTemplate["variables"][number],
    raw: string
  ): unknown => {
    const t = spec.type.toLowerCase();
    const trimmed = raw.trim();
    if (t === "integer" || t === "int") {
      if (!/^-?\d+$/.test(trimmed)) {
        throw new Error(`"${spec.name}" must be a whole integer.`);
      }
      return Number.parseInt(trimmed, 10);
    }
    if (t === "number" || t === "float") {
      const num = Number(trimmed);
      if (!Number.isFinite(num) || trimmed === "") {
        throw new Error(`"${spec.name}" must be a valid number.`);
      }
      return num;
    }
    if (t === "boolean" || t === "bool") {
      const lower = trimmed.toLowerCase();
      if (lower === "true") return true;
      if (lower === "false") return false;
      throw new Error(`"${spec.name}" must be true or false.`);
    }
    if (t === "array" || t === "list") {
      let parsed: unknown;
      try {
        parsed = JSON.parse(trimmed);
      } catch {
        throw new Error(
          `"${spec.name}" must be a valid JSON array (for example ["a", "b"]).`
        );
      }
      if (!Array.isArray(parsed)) {
        throw new Error(
          `"${spec.name}" must be a JSON array (for example ["a", "b"]).`
        );
      }
      return parsed;
    }
    if (t === "object" || t === "dict" || t === "json") {
      let parsed: unknown;
      try {
        parsed = JSON.parse(trimmed);
      } catch {
        throw new Error(
          `"${spec.name}" must be a valid JSON object (for example {"key": "value"}).`
        );
      }
      if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error(
          `"${spec.name}" must be a JSON object (for example {"key": "value"}).`
        );
      }
      return parsed;
    }
    return raw;
  };

  const handleRender = async () => {
    if (!selected) return;
    setValidationError(null);

    const payload: Record<string, unknown> = {};
    try {
      for (const spec of selected.variables) {
        const raw = values[spec.name];
        if (raw !== undefined && raw !== "") {
          payload[spec.name] = parseVariableValue(spec, raw);
        }
      }
    } catch (err) {
      setValidationError(
        err instanceof Error ? err.message : "Variable validation failed."
      );
      return;
    }

    const reqId = ++renderIdRef.current;
    setRendering(true);
    try {
      const res = await api.renderTemplate(selected.id, payload);
      if (reqId !== renderIdRef.current) return;
      setRendered(res);
    } catch (err) {
      if (reqId !== renderIdRef.current) return;
      setValidationError(
        err instanceof Error ? err.message : "Variable validation failed."
      );
    } finally {
      if (reqId === renderIdRef.current) {
        setRendering(false);
      }
    }
  };

  const handleCopy = async () => {
    if (!rendered) return;
    try {
      await navigator.clipboard.writeText(rendered.rendered_prompt);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
      toast.success("Rendered prompt copied.");
    } catch {
      toast.error("Copy failed. Select the text and copy manually.");
    }
  };

  const handleTryInWorkbench = () => {
    if (!rendered || !selected) return;
    setHandoff("workbench", {
      prompt: rendered.rendered_prompt,
      objective: selected.description,
      templateId: selected.id,
      source: "templates",
    });
    router.push("/#workbench");
  };

  const handleSendToCompare = () => {
    if (!rendered || !selected) return;
    setHandoff("compare", {
      candidateA: rendered.rendered_prompt,
      objective: selected.description,
      templateId: selected.id,
      source: "templates",
    });
    router.push("/compare");
  };

  const handleDownloadMd = () => {
    if (!rendered || !selected) return;
    const md = formatPromptAsMarkdown({
      title: selected.name,
      prompt: rendered.rendered_prompt,
      objective: selected.description,
      taskType: selected.category,
      score: rendered.lint_report.structural_score,
      estimatedTokens: rendered.lint_report.estimated_tokens,
    });
    const safeSlug = selected.id.replace(/[^a-z0-9_-]+/gi, "-").toLowerCase();
    const ok = downloadTextFile(
      `${safeSlug || "template-prompt"}.md`,
      md,
      "text/markdown;charset=utf-8"
    );
    if (ok) toast.success("Markdown downloaded.");
  };

  const handleCopyCli = async () => {
    if (!rendered || !selected) return;
    try {
      const cmd = buildCliCommand("lint", {
        prompt: rendered.rendered_prompt,
        objective: selected.description,
      });
      await navigator.clipboard.writeText(cmd);
      toast.success("CLI command copied to clipboard.");
    } catch {
      toast.error("Copy failed. Select the text and copy manually.");
    }
  };

  return (
    <div className="min-h-[100svh] flex flex-col bg-[#ffffff] text-[#000000]">
      <Header />

      <main className="flex-1">
        {/* Band 1: Lavender Header */}
        <section className="bg-[#e9ccff] border-b border-black">
          <div className="page-container py-10 sm:py-14 space-y-4">
            <span className="slush-badge inline-flex items-center gap-2 bg-[#ffffff] text-[#000000] border border-black rounded-full px-3.5 py-1 text-xs font-bold uppercase tracking-[0.032em]">
              <span
                className="h-2.5 w-2.5 rounded-full bg-[#5c4ade] border border-black"
                aria-hidden="true"
              />
              Versioned catalog
            </span>
            <h1 className="slush-display text-[#000000]">
              {templates.length || 14} TEMPLATE PACKS
            </h1>
            <p className="text-base sm:text-lg text-[#000000] leading-relaxed max-w-2xl">
              Provider-agnostic prompt blueprints with strict variable
              validation and automatic structural linting before you copy.
            </p>
          </div>
        </section>

        {/* Band 2: Paper White Master-Detail */}
        <section className="bg-[#ffffff]">
          <div className="page-container py-10 sm:py-12">
            {loading ? (
              <div
                className="slush-card-lg bg-[#ffffff] border border-black rounded-[28px] overflow-hidden"
                aria-live="polite"
                aria-busy="true"
              >
                <div className="grid grid-cols-1 lg:grid-cols-3 lg:divide-x divide-black">
                  <div className="p-5 space-y-3">
                    <div className="slush-skeleton h-11 w-full rounded-[20px] bg-[#e9e9e9]" />
                    {[1, 2, 3, 4, 5].map((i) => (
                      <div
                        key={i}
                        className="slush-skeleton h-16 w-full rounded-[16px] bg-[#e9e9e9]"
                      />
                    ))}
                  </div>
                  <div className="lg:col-span-2 p-6 sm:p-8 space-y-5">
                    <div className="slush-skeleton h-8 w-64 rounded-full bg-[#e9e9e9]" />
                    <div className="slush-skeleton h-4 w-full rounded-full bg-[#e9e9e9]" />
                    <div className="slush-skeleton h-11 w-full rounded-[20px] bg-[#e9e9e9]" />
                    <div className="slush-skeleton h-11 w-full rounded-[20px] bg-[#e9e9e9]" />
                    <div className="slush-skeleton h-11 w-52 rounded-full bg-[#e9e9e9]" />
                  </div>
                </div>
              </div>
            ) : loadError ? (
              <div className="slush-card bg-[#ffffff] border border-black rounded-[28px] p-8 sm:p-10 text-center space-y-4">
                <span className="h-12 w-12 rounded-full bg-[#fb4903] border border-black inline-flex items-center justify-center">
                  <AlertCircle
                    className="h-5 w-5 text-[#000000]"
                    aria-hidden="true"
                  />
                </span>
                <h2 className="text-xl font-bold text-[#000000]">
                  Could not load templates
                </h2>
                <p className="text-sm text-[#000000] max-w-md mx-auto leading-relaxed">
                  {loadError}. Make sure the Prompt Master backend API is
                  running, then try again.
                </p>
                <button
                  type="button"
                  onClick={fetchTemplates}
                  className="slush-cta min-h-[44px] px-6 rounded-full bg-[#000000] text-[#ffffff] border border-black text-sm font-semibold cursor-pointer"
                >
                  Retry loading
                </button>
              </div>
            ) : (
              <div className="slush-card-lg bg-[#ffffff] border border-black rounded-[28px] overflow-hidden">
                <div className="grid grid-cols-1 lg:grid-cols-3 lg:divide-x divide-black">
                  {/* Left: Filterable Template List */}
                  <div className="flex flex-col border-b lg:border-b-0 border-black">
                    <div className="p-4 sm:p-5 border-b border-black space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <label
                          htmlFor="tmpl-filter"
                          className="text-sm font-semibold text-[#000000]"
                        >
                          Filter templates
                        </label>
                        <span className="slush-badge inline-flex items-center px-2.5 py-0.5 rounded-full border border-black bg-[#e9e9e9] text-[#000000] text-xs font-bold font-mono tabular-nums">
                          {filteredTemplates.length}
                        </span>
                      </div>
                      <div className="relative">
                        <Search
                          className="h-4 w-4 text-[#000000] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                          aria-hidden="true"
                        />
                        <input
                          id="tmpl-filter"
                          type="text"
                          value={filter}
                          onChange={(e) => setFilter(e.target.value)}
                          placeholder="Search name or category..."
                          className="slush-field w-full min-h-[44px] pl-10 pr-4 rounded-full border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555]"
                        />
                      </div>
                    </div>

                    <div className="divide-y divide-black max-h-[680px] overflow-y-auto">
                      {filteredTemplates.length === 0 ? (
                        <p className="p-6 text-sm text-[#000000]">
                          No templates match &ldquo;{filter}&rdquo;. Try clearing
                          the filter.
                        </p>
                      ) : (
                        filteredTemplates.map((t) => {
                          const active = selected?.id === t.id;
                          return (
                            <button
                              key={t.id}
                              type="button"
                              onClick={() => chooseTemplate(t)}
                              aria-current={active ? "true" : undefined}
                              className={cn(
                                "w-full text-left px-4 sm:px-5 py-4 transition-colors cursor-pointer min-h-[44px]",
                                active
                                  ? "bg-[#dceeff] text-[#000000]"
                                  : "bg-[#ffffff] text-[#000000] hover:bg-[#e9e9e9]"
                              )}
                            >
                              <div className="flex items-baseline justify-between gap-2">
                                <span className="text-sm font-bold text-[#000000]">
                                  {t.name}
                                </span>
                                <span className="text-xs font-mono text-[#000000] shrink-0">
                                  v{t.version}
                                </span>
                              </div>
                              <p className="text-xs text-[#333333] line-clamp-2 mt-1">
                                {t.description}
                              </p>
                            </button>
                          );
                        })
                      )}
                    </div>
                  </div>

                  {/* Right: Variable Form + Rendered Output */}
                  <div className="lg:col-span-2 p-5 sm:p-8 space-y-6 bg-[#ffffff]">
                    {selected && (
                      <div className="space-y-6">
                        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4 pb-5 border-b border-black">
                          <div className="space-y-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <h2 className="text-2xl font-bold tracking-tight text-[#000000]">
                                {selected.name}
                              </h2>
                              <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#e9ccff] text-[#000000] text-xs font-mono font-bold">
                                {selected.category}
                              </span>
                              <span className="slush-badge inline-flex items-center px-2.5 py-0.5 rounded-full border border-black bg-[#ffffff] text-[#000000] text-xs font-mono font-bold">
                                v{selected.version}
                              </span>
                            </div>
                            <p className="text-sm text-[#000000] leading-relaxed">
                              {selected.intended_use}
                            </p>
                          </div>
                          <button
                            type="button"
                            onClick={loadExample}
                            className="slush-ghost min-h-[44px] px-5 rounded-full bg-[#ffffff] text-[#000000] border border-black text-sm font-semibold shrink-0 hover:bg-[#e9e9e9] cursor-pointer"
                          >
                            Load example
                          </button>
                        </div>

                        <form
                          noValidate
                          onSubmit={(e) => {
                            e.preventDefault();
                            void handleRender();
                          }}
                          className="space-y-6"
                        >
                          <div className="space-y-4">
                            {selected.variables.map((v) => {
                              const varType = v.type.toLowerCase();
                              const currentVal = values[v.name] || "";
                              const isMultiline =
                                varType === "array" ||
                                varType === "list" ||
                                varType === "object" ||
                                varType === "dict" ||
                                varType === "json" ||
                                currentVal.includes("\n") ||
                                currentVal.length > 80 ||
                                /(text|body|content|context|prompt|code|diff|schema|document|transcript|notes|instructions)/i.test(
                                  v.name
                                );

                              return (
                                <div key={v.name} className="space-y-1.5">
                                  <label
                                    htmlFor={`tv-${v.name}`}
                                    className="block text-sm font-semibold text-[#000000]"
                                  >
                                    <span className="font-mono">{v.name}</span>{" "}
                                    {v.required ? (
                                      <span aria-hidden="true">*</span>
                                    ) : (
                                      <span className="font-normal text-[#333333]">
                                        (optional)
                                      </span>
                                    )}
                                  </label>
                                  {isMultiline ? (
                                    <textarea
                                      id={`tv-${v.name}`}
                                      value={currentVal}
                                      rows={3}
                                      onChange={(e) => {
                                        setValues((prev) => ({
                                          ...prev,
                                          [v.name]: e.target.value,
                                        }));
                                        if (validationError)
                                          setValidationError(null);
                                      }}
                                      placeholder={v.description}
                                      aria-invalid={Boolean(
                                        validationError &&
                                          v.required &&
                                          !currentVal.trim()
                                      )}
                                      aria-describedby={
                                        validationError
                                          ? "tmpl-val-error"
                                          : undefined
                                      }
                                      className="slush-field w-full min-h-[88px] p-4 rounded-[20px] border border-black bg-[#ffffff] text-base font-mono text-[#000000] placeholder:text-[#555555] resize-y"
                                    />
                                  ) : (
                                    <input
                                      id={`tv-${v.name}`}
                                      type="text"
                                      value={currentVal}
                                      onChange={(e) => {
                                        setValues((prev) => ({
                                          ...prev,
                                          [v.name]: e.target.value,
                                        }));
                                        if (validationError)
                                          setValidationError(null);
                                      }}
                                      placeholder={v.description}
                                      aria-invalid={Boolean(
                                        validationError &&
                                          v.required &&
                                          !currentVal.trim()
                                      )}
                                      aria-describedby={
                                        validationError
                                          ? "tmpl-val-error"
                                          : undefined
                                      }
                                      className="slush-field w-full min-h-[44px] px-4 rounded-[20px] border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555]"
                                    />
                                  )}
                                  <p className="text-xs text-[#333333]">
                                    {v.description}
                                  </p>
                                </div>
                              );
                            })}
                          </div>

                          {validationError && (
                            <p
                              id="tmpl-val-error"
                              role="alert"
                              className="text-sm font-medium text-[#000000] bg-[#fb4903] border border-black rounded-[16px] px-4 py-3 flex items-start gap-2.5"
                            >
                              <AlertCircle
                                className="h-4 w-4 shrink-0 mt-0.5"
                                aria-hidden="true"
                              />
                              <span>{validationError}</span>
                            </p>
                          )}

                          <button
                            type="submit"
                            disabled={rendering}
                            className="slush-cta min-h-[44px] px-6 rounded-full bg-[#000000] text-[#ffffff] border border-black text-sm font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-55 cursor-pointer"
                          >
                            {rendering && (
                              <Loader2
                                className="h-4 w-4 animate-spin"
                                aria-hidden="true"
                              />
                            )}
                            Validate &amp; render template
                          </button>
                        </form>
                      </div>
                    )}

                    {rendered && (
                      <div className="space-y-4 pt-6 border-t border-black">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <div className="flex flex-wrap items-center gap-2">
                            <h3 className="text-lg font-bold tracking-tight text-[#000000]">
                              Rendered prompt
                            </h3>
                            <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#ffd731] text-[#000000] text-xs font-mono font-bold tabular-nums">
                              Lint {rendered.lint_report.structural_score}/100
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
                        <pre className="p-5 rounded-[20px] border border-black bg-[#dceeff] text-sm font-mono whitespace-pre-wrap break-words max-h-[460px] overflow-y-auto text-[#000000] leading-relaxed">
                          {rendered.rendered_prompt}
                        </pre>
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={handleTryInWorkbench}
                            className="slush-cta min-h-[44px] px-4 rounded-full bg-[#000000] text-[#ffffff] border border-black text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
                          >
                            <ArrowUpRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            <span>Try in Workbench</span>
                          </button>
                          <button
                            type="button"
                            onClick={handleSendToCompare}
                            className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                          >
                            <Scale className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            <span>Send to Compare</span>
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
                            onClick={handleCopyCli}
                            className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                          >
                            <Terminal className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            <span>Copy CLI</span>
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}
