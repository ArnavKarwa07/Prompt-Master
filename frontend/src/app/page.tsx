import Link from "next/link";
import {
  Hammer,
  Scale,
  LayoutTemplate,
  Plug,
  ArrowRight,
  ArrowUpRight,
  FolderOpen,
  FileText,
  KeyRound,
  Upload,
} from "lucide-react";
import { Header } from "@/components/header";
import { Footer } from "@/components/footer";
import { MarqueeStrip } from "@/components/marquee-strip";
import {
  SlushRibbon,
  RocketSticker,
  CoinSticker,
  CheckSticker,
  McpWalletSticker,
} from "@/components/slush-graphics";
import { ToolkitWorkbench } from "@/components/toolkit-workbench";

const SUPPORTED_FORMATS = [
  "PDF",
  "DOCX",
  "MD",
  "TXT",
  "PY",
  "TS",
  "JSON",
  "CSV",
];

const FREE_PROVIDERS = [
  "Gemini",
  "OpenRouter",
  "Cerebras",
  "Mistral",
  "Ollama",
];

const TOOLKIT_DECK = [
  {
    href: "/builder",
    title: "Builder",
    tag: "Instant",
    description:
      "Assemble prompts from objective, role, inputs, constraints, and failure handling without calling an LLM.",
    icon: Hammer,
    cardBg: "bg-[#ffffff]",
    textClass: "text-[#000000]",
    badgeBg: "bg-[#55db9c]",
    ctaClass: "slush-cta",
  },
  {
    href: "/compare",
    title: "Compare",
    tag: "A vs B",
    description:
      "Score Candidate A against B on the same rubric with live test cases and real latency readouts.",
    icon: Scale,
    cardBg: "bg-[#e9ccff]",
    textClass: "text-[#000000]",
    badgeBg: "bg-[#ffd731]",
    ctaClass: "slush-cta",
  },
  {
    href: "/templates",
    title: "Templates",
    tag: "14 Ready",
    description:
      "Versioned, provider-agnostic templates with strict required and optional variable validation.",
    icon: LayoutTemplate,
    cardBg: "bg-[#ffffff]",
    textClass: "text-[#000000]",
    badgeBg: "bg-[#fb4903]",
    ctaClass: "slush-cta",
  },
  {
    href: "/integrations",
    title: "MCP & Free APIs",
    tag: "CLI + Skill",
    description:
      "Connect Codex, Claude Code, Cursor, VS Code, or ChatGPT over MCP, plus free cloud and local providers.",
    icon: Plug,
    cardBg: "bg-[#5c4ade]",
    textClass: "text-[#ffffff]",
    badgeBg: "bg-[#55db9c]",
    ctaClass: "slush-ghost",
  },
];

export default function Home() {
  return (
    <div className="min-h-[100svh] flex flex-col bg-[#ffffff] text-[#000000]">
      {/* Flush #000000 Marquee Strip at page top */}
      <MarqueeStrip className="border-t-0" />

      <Header />

      <main className="flex-1">
        {/* BAND 1 — #dceeff Sky Wash: Hero with Electric Blue Ribbon + Giant Display Wordmark */}
        <section className="relative overflow-x-clip bg-[#dceeff] border-b border-black">
          {/* Decorative grainy Electric Blue (#4da2ff) tubular ribbon */}
          <div className="pointer-events-none absolute inset-x-0 top-1/2 -translate-y-1/2 overflow-hidden z-0">
            <SlushRibbon className="w-[120%] max-w-none -ml-[10%] h-[220px] sm:h-[300px] lg:h-[380px]" />
          </div>

          <div className="page-container relative z-10 py-14 sm:py-20 lg:py-28 flex flex-col items-center text-center">
            {/* Compact eyebrow pills */}
            <div className="flex flex-wrap items-center justify-center gap-2 mb-6 sm:mb-8">
              <span className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-black bg-[#ffffff] text-[0.75rem] font-bold uppercase tracking-[0.04em]">
                Web · MCP · Skill · CLI
              </span>
              <span className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-black bg-[#55db9c] text-[0.75rem] font-bold uppercase tracking-[0.04em]">
                Instant Checks · Free to Start
              </span>
            </div>

            {/* Giant crushed wordmark framed by 4 crisp rotated SVG stickers */}
            <div className="relative w-full max-w-6xl mx-auto px-2 sm:px-10 py-2">
              <RocketSticker className="hidden md:block absolute -top-10 left-4 lg:left-10 h-16 w-16 lg:h-20 lg:w-20 -rotate-12 pointer-events-none" />
              <CoinSticker className="hidden md:block absolute -top-8 right-6 lg:right-14 h-16 w-16 lg:h-20 lg:w-20 rotate-12 pointer-events-none" />
              <CheckSticker className="hidden md:block absolute -bottom-8 left-10 lg:left-24 h-14 w-14 lg:h-18 lg:w-18 -rotate-6 pointer-events-none" />
              <McpWalletSticker className="hidden md:block absolute -bottom-9 right-8 lg:right-20 h-16 w-16 lg:h-20 lg:w-20 rotate-6 pointer-events-none" />

              <h1
                className="slush-display text-[#000000] select-none"
                style={{ fontSize: "clamp(3.6rem, 13.5vw, 11rem)" }}
              >
                PROMPT MASTER
              </h1>
            </div>

            {/* Mobile sticker row (safe at 320px without overlap) */}
            <div
              className="flex md:hidden items-center justify-center gap-2 mt-4"
              aria-hidden="true"
            >
              <RocketSticker className="h-11 w-11 -rotate-6" />
              <CoinSticker className="h-11 w-11 rotate-6" />
              <CheckSticker className="h-11 w-11 -rotate-3" />
              <McpWalletSticker className="h-11 w-11 rotate-3" />
            </div>

            {/* Tagline card for crisp legibility over the ribbon */}
            <p className="mt-6 sm:mt-8 max-w-2xl rounded-full border border-black bg-[#ffffff] px-5 sm:px-7 py-3 text-tier-body font-medium text-[#000000]">
              Write, lint, evaluate, compare, and ship LLM prompts from one shared open-source engine.
            </p>

            {/* Primary Black CTA + Outlined White Ghost Pill */}
            <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
              <Link
                href="#workbench"
                className="slush-cta px-7 py-3 text-tier-small uppercase"
              >
                <span>Open Workbench</span>
                <ArrowRight className="h-4 w-4 shrink-0" aria-hidden="true" />
              </Link>
              <Link
                href="/dashboard"
                className="slush-ghost px-7 py-3 text-tier-small uppercase"
              >
                <FolderOpen className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>Projects &amp; Files</span>
              </Link>
            </div>
          </div>
        </section>

        {/* BAND 2 — #ffffff Paper White: Live Workbench */}
        <section
          id="workbench"
          aria-labelledby="workbench-heading"
          className="scroll-mt-36 lg:scroll-mt-24 bg-[#ffffff] border-b border-black py-12 sm:py-16 lg:py-20"
        >
          <div className="page-container space-y-6 sm:space-y-8">
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
              <div className="space-y-2.5 max-w-2xl">
                <span className="inline-flex items-center px-3 py-1 rounded-full border border-black bg-[#e9ccff] text-[0.75rem] font-bold uppercase tracking-[0.04em]">
                  Live Workbench
                </span>
                <h2
                  id="workbench-heading"
                  className="slush-display text-[#000000]"
                  style={{ fontSize: "clamp(2.4rem, 5vw, 4.25rem)" }}
                >
                  Test Your Prompt Now
                </h2>
              </div>
              <p className="text-tier-small text-[#000000]/80 max-w-md">
                Check prompts in one click, score against weighted rubrics, or rewrite with Gemini and other connected models.
              </p>
            </div>

            <ToolkitWorkbench />
          </div>
        </section>

        {/* BAND 3 — #cccccc Concrete Gray: Asymmetric ALL YOUR CONTEXT Collage */}
        <section
          aria-labelledby="context-heading"
          className="bg-[#cccccc] border-b border-black py-14 sm:py-20"
        >
          <div className="page-container space-y-8">
            <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-5">
              <div className="space-y-3">
                <span className="inline-flex items-center px-3 py-1 rounded-full border border-black bg-[#ffd731] text-[0.75rem] font-bold uppercase tracking-[0.04em]">
                  Workspace Grounding
                </span>
                <h2
                  id="context-heading"
                  className="slush-display text-[#000000]"
                  style={{ fontSize: "clamp(2.75rem, 7vw, 5.75rem)" }}
                >
                  All Your Context
                </h2>
              </div>
              <p className="text-tier-body font-medium text-[#000000] max-w-md">
                Attach specs, PDFs, docs, and source files directly to your projects so every prompt evaluation and rewrite stays grounded.
              </p>
            </div>

            {/* Asymmetric 12-Column Collage */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
              {/* Signature Split #5c4ade Voltage Violet UPLOAD FILES Card */}
              <Link
                href="/dashboard"
                className="group lg:col-span-7 slush-card-lg bg-[#5c4ade] text-[#ffffff] overflow-hidden grid grid-cols-1 sm:grid-cols-12 transition-transform hover:-translate-y-0.5"
              >
                <div className="sm:col-span-5 bg-[#ffffff] border-b sm:border-b-0 sm:border-r border-black p-6 sm:p-7 flex flex-col items-center justify-center gap-4">
                  <div className="w-32 h-32 sm:w-36 sm:h-36 rounded-[28px] border border-black bg-[#dceeff] flex items-center justify-center transition-transform group-hover:scale-105">
                    <Upload className="h-14 w-14 text-[#000000]" strokeWidth={1.75} aria-hidden="true" />
                  </div>
                  <span className="inline-flex items-center px-3 py-1 rounded-full border border-black bg-[#55db9c] text-[#000000] text-[0.75rem] font-bold uppercase tracking-[0.04em]">
                    Drag &amp; Drop Ready
                  </span>
                </div>

                <div className="sm:col-span-7 p-6 sm:p-8 flex flex-col justify-between gap-6">
                  <div className="space-y-3">
                    <span className="inline-flex items-center px-3 py-1 rounded-full border border-black bg-[#e9ccff] text-[#000000] text-[0.75rem] font-bold uppercase tracking-[0.04em]">
                      Context Pack
                    </span>
                    <h3 className="slush-display text-[#ffffff] text-4xl sm:text-5xl">
                      Upload Files
                    </h3>
                    <p className="text-tier-small text-[#ffffff]/90 max-w-sm">
                      Upload project files once and ground every prompt rewrite without re-pasting specs.
                    </p>
                  </div>

                  <span className="slush-ghost px-5 self-start text-[0.75rem] uppercase">
                    <span>Open Dashboard</span>
                    <ArrowUpRight className="h-4 w-4 shrink-0" aria-hidden="true" />
                  </span>
                </div>
              </Link>

              {/* Right Column Stacked Collage Cards */}
              <div className="lg:col-span-5 flex flex-col gap-5">
                {/* #e9ccff Lavender Supported Formats Card */}
                <div className="slush-card bg-[#e9ccff] p-6 space-y-4">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="font-display text-2xl text-[#000000] leading-none">
                      Supported Formats
                    </h3>
                    <FileText className="h-5 w-5 text-[#000000]" aria-hidden="true" />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {SUPPORTED_FORMATS.map((fmt) => (
                      <span
                        key={fmt}
                        className="inline-flex items-center px-3.5 py-1.5 rounded-full border border-black bg-[#ffffff] text-[0.75rem] font-mono font-bold text-[#000000]"
                      >
                        .{fmt.toLowerCase()}
                      </span>
                    ))}
                  </div>
                </div>

                {/* Bottom Split: #ffffff Projects Card + #ffd731 Free APIs Sticker Card */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-5 flex-1">
                  <Link
                    href="/dashboard"
                    className="slush-card bg-[#ffffff] p-5 flex flex-col justify-between gap-4 hover:bg-[#e9e9e9] transition-colors"
                  >
                    <div className="flex items-center justify-between">
                      <FolderOpen className="h-5 w-5 text-[#000000]" aria-hidden="true" />
                      <ArrowUpRight className="h-4 w-4 text-[#000000]" aria-hidden="true" />
                    </div>
                    <div>
                      <h3 className="font-display text-2xl text-[#000000] leading-none">
                        Projects &amp; History
                      </h3>
                      <p className="text-tier-caption text-[#000000]/80 mt-1.5">
                        Organize workspaces and inspect saved optimization revisions.
                      </p>
                    </div>
                  </Link>

                  <Link
                    href="/integrations#providers"
                    className="slush-card bg-[#ffd731] p-5 flex flex-col justify-between gap-4 hover:bg-[#e9e9e9] transition-colors"
                  >
                    <div className="flex items-center justify-between">
                      <KeyRound className="h-5 w-5 text-[#000000]" aria-hidden="true" />
                      <ArrowUpRight className="h-4 w-4 text-[#000000]" aria-hidden="true" />
                    </div>
                    <div className="space-y-2">
                      <h3 className="font-display text-2xl text-[#000000] leading-none">
                        Free LLM Keys
                      </h3>
                      <div className="flex flex-wrap gap-1.5">
                        {FREE_PROVIDERS.map((p) => (
                          <span
                            key={p}
                            className="inline-flex items-center px-2 py-0.5 rounded-full border border-black bg-[#ffffff] text-xs font-bold uppercase"
                          >
                            {p}
                          </span>
                        ))}
                      </div>
                    </div>
                  </Link>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* BAND 4 — #dceeff Sky Wash: Clean 4-Card Toolkit Deck */}
        <section
          aria-labelledby="toolkit-heading"
          className="bg-[#dceeff] py-14 sm:py-20"
        >
          <div className="page-container space-y-8">
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
              <div className="space-y-2.5">
                <span className="inline-flex items-center px-3 py-1 rounded-full border border-black bg-[#ffffff] text-[0.75rem] font-bold uppercase tracking-[0.04em]">
                  Full Toolkit
                </span>
                <h2
                  id="toolkit-heading"
                  className="slush-display text-[#000000]"
                  style={{ fontSize: "clamp(2.5rem, 5.5vw, 4.5rem)" }}
                >
                  One Shared Engine
                </h2>
              </div>
              <p className="text-tier-small text-[#000000]/80 max-w-md">
                Every workflow runs on the same check rules, rubric definitions, and template validator.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {TOOLKIT_DECK.map((tool) => {
                const Icon = tool.icon;
                const isDark = tool.textClass === "text-[#ffffff]";
                return (
                  <Link
                    key={tool.href}
                    href={tool.href}
                    className={`group rounded-[24px] border border-black p-6 flex flex-col justify-between gap-6 transition-transform hover:-translate-y-0.5 ${tool.cardBg} ${tool.textClass}`}
                  >
                    <div className="space-y-4">
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className={`h-11 w-11 rounded-full border border-black ${tool.badgeBg} text-[#000000] flex items-center justify-center shrink-0`}
                        >
                          <Icon className="h-5 w-5" aria-hidden="true" />
                        </span>
                        <span className="inline-flex items-center px-3 py-1 rounded-full border border-black bg-[#ffffff] text-[#000000] text-[0.75rem] font-bold uppercase tracking-[0.032em]">
                          {tool.tag}
                        </span>
                      </div>

                      <div className="space-y-2">
                        <h3 className={`slush-display text-3xl leading-none ${tool.textClass}`}>
                          {tool.title}
                        </h3>
                        <p
                          className={`text-tier-small leading-relaxed ${
                            isDark ? "text-[#ffffff]/90" : "text-[#000000]/80"
                          }`}
                        >
                          {tool.description}
                        </p>
                      </div>
                    </div>

                    <span className={`${tool.ctaClass} px-4 text-[0.75rem] uppercase self-start`}>
                      <span>Open</span>
                      <ArrowUpRight className="h-4 w-4 shrink-0" aria-hidden="true" />
                    </span>
                  </Link>
                );
              })}
            </div>
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}
