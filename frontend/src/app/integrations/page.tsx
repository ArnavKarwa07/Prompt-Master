"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Copy, Check, Search, ExternalLink, AlertCircle } from "lucide-react";
import { Header } from "@/components/header";
import { Footer } from "@/components/footer";
import {
  api,
  type KnowledgeDocSummary,
  type KnowledgeSource,
} from "@/lib/api";
import { toast } from "sonner";
import { cn } from "@/lib/utils";

const FREE_PROVIDERS: Array<{
  id: string;
  name: string;
  badge: string;
  model: string;
  note: string;
  env: string;
}> = [
  {
    id: "gemini",
    name: "Google AI Studio (Gemini API)",
    badge: "Recommended default",
    model: "gemini-3.5-flash-lite",
    note: "Generous free quota and official OpenAI-compatible endpoint. Privacy note: Google's free tier may use prompts to improve its products; do not send sensitive data.",
    env: `LLM_PROVIDER=gemini
GEMINI_API_KEY=your_key_from_aistudio_google_com
LLM_MODEL=gemini-3.5-flash-lite`,
  },
  {
    id: "openrouter",
    name: "OpenRouter (:free models)",
    badge: "Free models",
    model: "deepseek/deepseek-r1:free",
    note: "Single key for multiple free-tier open models. Daily request limits apply.",
    env: `LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=your_openrouter_key
LLM_MODEL=deepseek/deepseek-r1:free`,
  },
  {
    id: "groq",
    name: "Groq",
    badge: "Updated models",
    model: "openai/gpt-oss-120b",
    note: "Fast inference. Note: Groq retired Llama 3.1/3.3 from its free/dev tier in Aug 2026; use openai/gpt-oss-120b or openai/gpt-oss-20b.",
    env: `LLM_PROVIDER=groq
GROQ_API_KEY=your_groq_key
LLM_MODEL=openai/gpt-oss-120b`,
  },
  {
    id: "ollama",
    name: "Ollama (Local)",
    badge: "Zero API key",
    model: "llama3.1",
    note: "Runs completely offline on your own machine with no external account or data sharing.",
    env: `LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.1`,
  },
];

const MCP_SNIPPETS: Array<{
  id: string;
  title: string;
  path: string;
  code: string;
}> = [
  {
    id: "codex",
    title: "OpenAI Codex CLI",
    path: "~/.codex/config.toml",
    code: `[mcp_servers.prompt_master]
command = "python"
args = ["-m", "promptmaster.mcp_server", "--transport", "stdio"]
cwd = "/ABSOLUTE/PATH/TO/Prompt-Master/backend"`,
  },
  {
    id: "claude",
    title: "Claude Code",
    path: ".mcp.json",
    code: `{
  "mcpServers": {
    "prompt-master": {
      "type": "stdio",
      "command": "python",
      "args": ["-m", "promptmaster.mcp_server", "--transport", "stdio"],
      "cwd": "/ABSOLUTE/PATH/TO/Prompt-Master/backend"
    }
  }
}`,
  },
  {
    id: "cursor",
    title: "Cursor",
    path: ".cursor/mcp.json",
    code: `{
  "mcpServers": {
    "prompt-master": {
      "command": "python",
      "args": ["-m", "promptmaster.mcp_server", "--transport", "stdio"],
      "cwd": "/ABSOLUTE/PATH/TO/Prompt-Master/backend"
    }
  }
}`,
  },
  {
    id: "vscode",
    title: "VS Code / GitHub Copilot",
    path: ".vscode/mcp.json",
    code: `{
  "servers": {
    "prompt-master": {
      "type": "stdio",
      "command": "python",
      "args": ["-m", "promptmaster.mcp_server", "--transport", "stdio"],
      "cwd": "\${workspaceFolder}/backend"
    }
  }
}`,
  },
];

const SKILL_SNIPPET = `# Canonical location (Codex, Cursor, VS Code/Copilot discover automatically):
.agents/skills/prompt-master/SKILL.md

# Symlink for Claude Code (avoid maintaining divergent copies):
mkdir -p .claude/skills && ln -s ../../.agents/skills/prompt-master .claude/skills/prompt-master`;

const CLI_SNIPPET = `cd backend && pip install -e ".[mcp]"

promptmaster lint my_prompt.txt --fail-on-issues
promptmaster build --objective "Extract invoice JSON" --output-format "Strict JSON"
promptmaster evaluate my_prompt.txt --rubric coding --no-model
promptmaster compare --a v1.txt --b v2.txt --objective "Triage bugs"
promptmaster templates --render structured_extraction --var schema='{"name":"string"}' --var source_text='Acme'
promptmaster mcp --transport streamable-http --port 8001`;

export default function IntegrationsPage() {
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [docs, setDocs] = useState<KnowledgeDocSummary[]>([]);
  const [sources, setSources] = useState<KnowledgeSource[]>([]);
  const [loadingKnowledge, setLoadingKnowledge] = useState(true);
  const [knowledgeError, setKnowledgeError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const kbReqIdRef = useRef(0);

  const loadKnowledge = useCallback(() => {
    const reqId = ++kbReqIdRef.current;
    setLoadingKnowledge(true);
    setKnowledgeError(null);
    Promise.allSettled([api.listKnowledge(), api.getKnowledgeSources()])
      .then(([docsRes, srcRes]) => {
        if (reqId !== kbReqIdRef.current) return;
        const errors: string[] = [];
        if (docsRes.status === "fulfilled") {
          setDocs(docsRes.value.documents);
        } else {
          setDocs([]);
          errors.push(
            docsRes.reason instanceof Error
              ? docsRes.reason.message
              : "Could not load knowledge documents."
          );
        }
        if (srcRes.status === "fulfilled") {
          setSources(srcRes.value.sources);
        } else {
          setSources([]);
          errors.push(
            srcRes.reason instanceof Error
              ? srcRes.reason.message
              : "Could not load verified sources."
          );
        }
        if (errors.length > 0) {
          setKnowledgeError(errors.join(" "));
        }
      })
      .finally(() => {
        if (reqId === kbReqIdRef.current) {
          setLoadingKnowledge(false);
        }
      });
  }, []);

  useEffect(() => {
    const reqId = ++kbReqIdRef.current;
    Promise.allSettled([api.listKnowledge(), api.getKnowledgeSources()])
      .then(([docsRes, srcRes]) => {
        if (reqId !== kbReqIdRef.current) return;
        const errors: string[] = [];
        if (docsRes.status === "fulfilled") {
          setDocs(docsRes.value.documents);
        } else {
          setDocs([]);
          errors.push(
            docsRes.reason instanceof Error
              ? docsRes.reason.message
              : "Could not load knowledge documents."
          );
        }
        if (srcRes.status === "fulfilled") {
          setSources(srcRes.value.sources);
        } else {
          setSources([]);
          errors.push(
            srcRes.reason instanceof Error
              ? srcRes.reason.message
              : "Could not load verified sources."
          );
        }
        if (errors.length > 0) {
          setKnowledgeError(errors.join(" "));
        }
      })
      .finally(() => {
        if (reqId === kbReqIdRef.current) {
          setLoadingKnowledge(false);
        }
      });
    return () => {
      kbReqIdRef.current += 1;
    };
  }, []);

  const copySnippet = async (id: string, code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1800);
      toast.success("Copied to clipboard.");
    } catch {
      toast.error("Copy failed. Select the snippet and copy manually.");
    }
  };

  const handleSearch = async () => {
    const reqId = ++kbReqIdRef.current;
    setSearching(true);
    setKnowledgeError(null);
    try {
      if (!query.trim()) {
        const res = await api.listKnowledge();
        if (reqId !== kbReqIdRef.current) return;
        setDocs(res.documents);
      } else {
        const res = await api.searchKnowledge(query.trim());
        if (reqId !== kbReqIdRef.current) return;
        setDocs(res.results);
      }
    } catch (err) {
      if (reqId !== kbReqIdRef.current) return;
      const msg = err instanceof Error ? err.message : "Search failed";
      setKnowledgeError(msg);
      toast.error(msg);
    } finally {
      if (reqId === kbReqIdRef.current) {
        setSearching(false);
      }
    }
  };

  return (
    <div className="min-h-[100svh] flex flex-col bg-[#ffffff] text-[#000000]">
      <Header />

      <main className="flex-1">
        {/* Band 1: Sky Wash Header */}
        <section className="bg-[#dceeff] border-b border-black">
          <div className="page-container py-10 sm:py-14 space-y-5">
            <span className="slush-badge inline-flex items-center gap-2 bg-[#ffffff] text-[#000000] border border-black rounded-full px-3.5 py-1 text-xs font-bold uppercase tracking-[0.032em]">
              <span
                className="h-2.5 w-2.5 rounded-full bg-[#4da2ff] border border-black"
                aria-hidden="true"
              />
              Open protocols &amp; free tiers
            </span>
            <h1 className="slush-display text-[#000000]">MCP &amp; FREE APIs</h1>
            <p className="text-base sm:text-lg text-[#000000] leading-relaxed max-w-2xl">
              Connect Prompt Master to AI coding tools, run it from your
              terminal, or pick a free LLM provider for model-assisted rewrites
              and live test runs.
            </p>
            <nav
              aria-label="Page sections"
              className="flex flex-wrap items-center gap-2 pt-1"
            >
              {[
                { href: "#providers", label: "Free APIs" },
                { href: "#mcp", label: "MCP Configs" },
                { href: "#skill", label: "Agent Skill" },
                { href: "#cli", label: "CLI" },
                { href: "#knowledge", label: "Knowledge Base" },
              ].map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  className="slush-pill min-h-[44px] px-4 rounded-full border border-black bg-[#ffffff] text-[#000000] text-sm font-semibold inline-flex items-center hover:bg-[#000000] hover:text-[#ffffff] transition-colors"
                >
                  {item.label}
                </a>
              ))}
            </nav>
          </div>
        </section>

        {/* Band 2: Paper White — Free LLM API Presets */}
        <section id="providers" className="bg-[#ffffff] border-b border-black">
          <div className="page-container py-12 sm:py-16 space-y-6">
            <div className="space-y-2 max-w-3xl">
              <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#000000]">
                Free LLM API presets
              </h2>
              <p className="text-base text-[#000000] leading-relaxed">
                Instant prompt checks, builder, templates, and side-by-side
                comparisons work out of the box. Add one preset in{" "}
                <code className="font-mono bg-[#e9e9e9] border border-black rounded px-1.5 py-0.5 text-sm">
                  backend/.env
                </code>{" "}
                to enable Improve, Model-assisted Evaluation, and Test Runs.
              </p>
            </div>

            <div className="slush-card-lg bg-[#ffffff] border border-black rounded-[28px] divide-y divide-black overflow-hidden">
              {FREE_PROVIDERS.map((p) => {
                const isDefault = p.id === "gemini";
                return (
                  <div
                    key={p.id}
                    className={cn(
                      "p-5 sm:p-7 grid grid-cols-1 lg:grid-cols-2 gap-5 lg:gap-8",
                      isDefault ? "bg-[#dceeff]" : "bg-[#ffffff]"
                    )}
                  >
                    <div className="space-y-2.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <h3 className="text-lg font-bold text-[#000000]">
                          {p.name}
                        </h3>
                        <span
                          className={cn(
                            "slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black text-xs font-bold",
                            isDefault
                              ? "bg-[#000000] text-[#ffffff]"
                              : p.id === "ollama"
                              ? "bg-[#e9ccff] text-[#000000]"
                              : "bg-[#e9e9e9] text-[#000000]"
                          )}
                        >
                          {p.badge}
                        </span>
                      </div>
                      <p className="text-xs font-mono font-semibold text-[#000000]">
                        Default model: {p.model}
                      </p>
                      <p className="text-sm text-[#000000] leading-relaxed">
                        {p.note}
                      </p>
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-mono font-semibold text-[#000000]">
                          backend/.env
                        </span>
                        <button
                          type="button"
                          onClick={() => copySnippet(`env-${p.id}`, p.env)}
                          className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                        >
                          {copiedId === `env-${p.id}` ? (
                            <Check className="h-3.5 w-3.5" aria-hidden="true" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                          {copiedId === `env-${p.id}` ? "Copied" : "Copy .env"}
                        </button>
                      </div>
                      <pre className="p-4 rounded-[16px] border border-black bg-[#ffffff] text-xs sm:text-sm font-mono overflow-x-auto text-[#000000]">
                        {p.env}
                      </pre>
                    </div>
                  </div>
                );
              })}
            </div>

            <p className="text-sm text-[#000000]">
              Also supported via{" "}
              <code className="font-mono font-semibold">LLM_PROVIDER</code>:{" "}
              <code className="font-mono">cerebras</code>,{" "}
              <code className="font-mono">mistral</code>,{" "}
              <code className="font-mono">nvidia</code>,{" "}
              <code className="font-mono">together</code>,{" "}
              <code className="font-mono">openai</code>, and any custom{" "}
              <code className="font-mono">openai_compatible</code> endpoint.
            </p>
          </div>
        </section>

        {/* Band 3: Concrete Gray — MCP Configs, Skill & CLI */}
        <section className="bg-[#cccccc] border-b border-black">
          <div className="page-container py-12 sm:py-16 space-y-12">
            {/* MCP Client Configs */}
            <div id="mcp" className="space-y-6">
              <div className="space-y-2 max-w-3xl">
                <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#000000]">
                  MCP client configs
                </h2>
                <p className="text-base text-[#000000] leading-relaxed">
                  Exposes 9 tools, 12{" "}
                  <code className="font-mono">promptmaster://</code> resources,
                  and 6 workflow prompts over stdio or Streamable HTTP.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {MCP_SNIPPETS.map((s) => (
                  <article
                    key={s.id}
                    className="slush-card bg-[#ffffff] border border-black rounded-[24px] p-5 sm:p-6 space-y-4"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h3 className="text-lg font-bold text-[#000000]">
                          {s.title}
                        </h3>
                        <p className="text-xs font-mono text-[#333333]">
                          {s.path}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => copySnippet(s.id, s.code)}
                        className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer shrink-0"
                      >
                        {copiedId === s.id ? (
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                        {copiedId === s.id ? "Copied" : "Copy"}
                      </button>
                    </div>
                    <pre className="p-4 rounded-[16px] border border-black bg-[#e9e9e9] text-xs font-mono overflow-x-auto text-[#000000]">
                      {s.code}
                    </pre>
                  </article>
                ))}
              </div>

              <div className="bg-[#ffffff] border border-black rounded-[20px] p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center gap-3">
                <span className="slush-badge inline-flex items-center gap-1.5 px-3 py-0.5 rounded-full border border-black bg-[#ffd731] text-[#000000] text-xs font-bold shrink-0 self-start">
                  <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
                  Setup tip
                </span>
                <p className="text-sm text-[#000000] leading-relaxed">
                  These snippets match each client&apos;s official MCP config
                  format. Replace the absolute path to your{" "}
                  <code className="font-mono">backend</code> directory and
                  restart your client after saving.
                </p>
              </div>
            </div>

            {/* Agent Skill */}
            <div
              id="skill"
              className="slush-card bg-[#ffffff] border border-black rounded-[28px] p-5 sm:p-7 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-2xl font-bold tracking-tight text-[#000000]">
                    Portable Agent Skill
                  </h2>
                  <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#e9ccff] text-[#000000] text-xs font-mono font-bold">
                    .agents/skills/prompt-master/
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => copySnippet("skill-cmd", SKILL_SNIPPET)}
                  className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                >
                  {copiedId === "skill-cmd" ? (
                    <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {copiedId === "skill-cmd" ? "Copied" : "Copy"}
                </button>
              </div>
              <p className="text-sm text-[#000000] max-w-3xl leading-relaxed">
                Follows the open Agent Skills specification with YAML
                frontmatter, progressive-disclosure reference docs, and a
                standalone{" "}
                <code className="font-mono font-semibold">
                  scripts/validate_prompt.py
                </code>{" "}
                fallback. Uses Prompt Master MCP tools when connected and stays
                useful offline without them.
              </p>
              <pre className="p-4 rounded-[16px] border border-black bg-[#e9e9e9] text-xs sm:text-sm font-mono overflow-x-auto text-[#000000]">
                {SKILL_SNIPPET}
              </pre>
            </div>

            {/* CLI Quickstart */}
            <div
              id="cli"
              className="slush-card bg-[#ffffff] border border-black rounded-[28px] p-5 sm:p-7 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-2xl font-bold tracking-tight text-[#000000]">
                  CLI quickstart
                </h2>
                <button
                  type="button"
                  onClick={() => copySnippet("cli-cmd", CLI_SNIPPET)}
                  className="slush-ghost min-h-[44px] px-4 rounded-full bg-[#ffffff] text-[#000000] border border-black text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-[#e9e9e9] cursor-pointer"
                >
                  {copiedId === "cli-cmd" ? (
                    <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  {copiedId === "cli-cmd" ? "Copied" : "Copy"}
                </button>
              </div>
              <pre className="p-4 rounded-[16px] border border-black bg-[#e9e9e9] text-xs sm:text-sm font-mono overflow-x-auto text-[#000000]">
                {CLI_SNIPPET}
              </pre>
            </div>
          </div>
        </section>

        {/* Band 4: Paper White — Sourced Knowledge Base */}
        <section id="knowledge" className="bg-[#ffffff]">
          <div className="page-container py-12 sm:py-16 space-y-6">
            <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-5">
              <div className="space-y-2 max-w-2xl">
                <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#000000]">
                  Sourced knowledge base
                </h2>
                <p className="text-base text-[#000000]">
                  Compact Markdown &amp; JSON reference library with lexical
                  full-text search — no vector database required.
                </p>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-end gap-3">
                <div className="space-y-1">
                  <label
                    htmlFor="kb-search"
                    className="block text-sm font-semibold text-[#000000]"
                  >
                    Search references
                  </label>
                  <input
                    id="kb-search"
                    type="text"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                    placeholder="e.g. delimiters, JSON, RAG..."
                    className="slush-field min-h-[44px] w-full sm:w-64 px-4 rounded-full border border-black bg-[#ffffff] text-base text-[#000000] placeholder:text-[#555555]"
                  />
                </div>
                <button
                  type="button"
                  disabled={searching}
                  onClick={handleSearch}
                  className="slush-cta min-h-[44px] px-6 rounded-full bg-[#000000] text-[#ffffff] border border-black text-sm font-semibold inline-flex items-center justify-center gap-2 disabled:opacity-55 cursor-pointer shrink-0"
                >
                  <Search className="h-4 w-4" aria-hidden="true" />
                  Search
                </button>
              </div>
            </div>

            {loadingKnowledge || searching ? (
              <div
                className="slush-card-lg bg-[#ffffff] border border-black rounded-[24px] p-5 space-y-3"
                aria-live="polite"
                aria-busy="true"
              >
                {[1, 2, 3, 4].map((i) => (
                  <div
                    key={i}
                    className="slush-skeleton h-14 w-full rounded-[16px] bg-[#e9e9e9]"
                  />
                ))}
              </div>
            ) : knowledgeError ? (
              <div
                role="alert"
                className="slush-card bg-[#ffffff] border border-black rounded-[24px] p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="flex items-start gap-3">
                  <span className="h-8 w-8 rounded-full border border-black bg-[#fb4903] text-[#000000] inline-flex items-center justify-center shrink-0">
                    <AlertCircle className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div className="space-y-1">
                    <h3 className="text-base font-bold text-[#000000]">
                      Could not reach knowledge base API
                    </h3>
                    <p className="text-sm text-[#000000]">
                      {knowledgeError} Make sure the Prompt Master backend API
                      is running, then retry.
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={loadKnowledge}
                  className="slush-cta min-h-[44px] px-6 rounded-full bg-[#000000] text-[#ffffff] border border-black text-sm font-semibold shrink-0 cursor-pointer"
                >
                  Retry
                </button>
              </div>
            ) : docs.length > 0 ? (
              <div className="slush-card-lg bg-[#ffffff] border border-black rounded-[24px] divide-y divide-black overflow-hidden">
                {docs.map((d) => (
                  <div
                    key={d.id}
                    className="px-5 py-4 flex flex-col sm:flex-row sm:items-baseline justify-between gap-2"
                  >
                    <div className="space-y-0.5 min-w-0">
                      <h3 className="text-sm font-bold text-[#000000]">
                        {d.title}
                      </h3>
                      <p className="text-sm text-[#333333]">{d.summary}</p>
                    </div>
                    <span className="slush-badge inline-flex items-center px-3 py-0.5 rounded-full border border-black bg-[#e9e9e9] text-[#000000] text-xs font-bold font-mono shrink-0 self-start">
                      {d.category}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="slush-card bg-[#e9e9e9] border border-black rounded-[20px] p-5 text-sm text-[#000000]">
                {query.trim()
                  ? `No reference documents matched "${query.trim()}". Try a broader keyword or clear the search.`
                  : "No reference documents are currently available."}
              </div>
            )}

            {sources.length > 0 && (
              <div className="space-y-3 pt-4">
                <h3 className="text-sm font-bold uppercase tracking-wider text-[#000000]">
                  Verified primary sources
                </h3>
                <ul className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-3 text-sm">
                  {sources.map((src) => (
                    <li
                      key={src.id}
                      className="flex items-baseline gap-2 min-w-0"
                    >
                      <a
                        href={src.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-[#000000] underline underline-offset-4 hover:bg-[#e9ccff] px-1 -mx-1 rounded truncate inline-flex items-center gap-1.5 font-medium"
                      >
                        <span className="truncate">{src.name}</span>
                        <ExternalLink
                          className="h-3.5 w-3.5 shrink-0"
                          aria-hidden="true"
                        />
                      </a>
                      <span className="text-xs font-mono text-[#333333] shrink-0">
                        {src.last_verified}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}
