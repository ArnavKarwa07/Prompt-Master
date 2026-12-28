import Link from "next/link";
import {
  CheckSticker,
  CoinSticker,
  McpWalletSticker,
  RocketSticker,
} from "@/components/slush-graphics";

const FOOTER_LINKS = [
  { href: "/", label: "Workbench" },
  { href: "/dashboard", label: "Projects & Files" },
  { href: "/builder", label: "Builder" },
  { href: "/compare", label: "Compare" },
  { href: "/templates", label: "Templates" },
  { href: "/integrations#providers", label: "Free LLM APIs" },
  { href: "/integrations", label: "MCP & Skill" },
];

export function Footer() {
  return (
    <footer className="border-t border-black bg-[#ffffff]">
      <div className="page-container py-10 sm:py-12 flex flex-col gap-8">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
          <div className="flex items-center gap-3.5">
            <span className="h-12 w-12 rounded-full bg-[#000000] text-[#ffffff] border border-black flex items-center justify-center font-display text-xl leading-none shrink-0">
              PM
            </span>
            <div>
              <p className="font-display text-2xl text-[#000000] leading-none">
                Prompt Master
              </p>
              <p className="text-tier-small text-[#000000]/75 mt-1">
                Open-source prompt engineering toolkit across Web, MCP, Skill, and CLI.
              </p>
            </div>
          </div>

          {/* Flat SVG Stickers */}
          <div className="flex items-center gap-2" aria-hidden="true">
            <RocketSticker className="h-11 w-11 -rotate-6" />
            <CoinSticker className="h-11 w-11 rotate-6" />
            <CheckSticker className="h-11 w-11 -rotate-3" />
            <McpWalletSticker className="h-11 w-11 rotate-3" />
          </div>
        </div>

        <nav
          aria-label="Footer"
          className="pt-6 border-t border-black flex flex-wrap items-center justify-between gap-4"
        >
          <div className="flex flex-wrap items-center gap-2">
            {FOOTER_LINKS.map((link) => (
              <Link
                key={link.href + link.label}
                href={link.href}
                className="slush-ghost px-4 text-[0.75rem] uppercase"
              >
                {link.label}
              </Link>
            ))}
          </div>

          <Link
            href="https://github.com/ArnavKarwa07/Prompt-Master"
            target="_blank"
            rel="noopener noreferrer"
            className="slush-cta px-5 text-[0.75rem] uppercase"
          >
            GitHub
          </Link>
        </nav>

        <p className="text-tier-caption text-[#000000]/70">
          Instant structural checks run with no model tokens. Verify live outputs anytime in Compare &amp; Test.
        </p>
      </div>
    </footer>
  );
}
