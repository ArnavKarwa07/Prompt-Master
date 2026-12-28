"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Plus,
  X,
  Hammer,
  Scale,
  Upload,
  Plug,
  LayoutTemplate,
  ArrowUpRight,
} from "lucide-react";
import { SignInButton, UserButton, useUser } from "@clerk/nextjs";
import { type ToolkitStatus } from "@/lib/api";
import { useClerkEnabled } from "@/components/clerk-status";
import { cn } from "@/lib/utils";

const STATUS_URL = `${(
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1"
).replace(/\/+$/, "")}/toolkit/status`;

const NAV_LINKS = [
  { href: "/", label: "Workbench", exact: true },
  { href: "/dashboard", label: "Projects" },
  { href: "/builder", label: "Builder" },
  { href: "/compare", label: "Compare" },
  { href: "/templates", label: "Templates" },
  { href: "/integrations", label: "MCP & APIs" },
];

const QUICK_MENU_LINKS = [
  { href: "/builder", label: "New Prompt in Builder", icon: Hammer },
  { href: "/compare", label: "Compare A vs B", icon: Scale },
  { href: "/dashboard", label: "Upload Context File", icon: Upload },
  { href: "/templates", label: "Browse 14 Templates", icon: LayoutTemplate },
  { href: "/integrations#providers", label: "Configure Free LLM APIs", icon: Plug },
];

function ClerkAuthButton() {
  const { isSignedIn, isLoaded } = useUser();
  if (!isLoaded) return null;

  if (isSignedIn) {
    return (
      <UserButton
        signInUrl="/"
        appearance={{
          elements: {
            avatarBox: "w-10 h-10 border border-black rounded-full",
          },
        }}
      />
    );
  }

  return (
    <SignInButton mode="modal">
      <button
        type="button"
        className="slush-ghost h-11 px-4 text-tier-caption uppercase cursor-pointer"
      >
        Sign in
      </button>
    </SignInButton>
  );
}

export function Header() {
  const pathname = usePathname();
  const clerkEnabled = useClerkEnabled();
  const [menuOpen, setMenuOpen] = useState(false);
  const [status, setStatus] = useState<ToolkitStatus | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let active = true;
    let controller: AbortController | null = null;
    let timeoutId: ReturnType<typeof setTimeout> | null = null;

    const clearPending = () => {
      if (timeoutId !== null) {
        clearTimeout(timeoutId);
        timeoutId = null;
      }
      controller?.abort();
    };

    const fetchStatus = () => {
      clearPending();
      const nextController = new AbortController();
      controller = nextController;
      timeoutId = setTimeout(() => {
        nextController.abort();
      }, 8_000);

      fetch(STATUS_URL, { signal: nextController.signal })
        .then(async (res) => {
          if (!res.ok) throw new Error(`Status check failed: ${res.status}`);
          return (await res.json()) as ToolkitStatus;
        })
        .then((data) => {
          if (active && controller === nextController) setStatus(data);
        })
        .catch((err: unknown) => {
          if (err instanceof DOMException && err.name === "AbortError") {
            if (active && controller === nextController) setStatus(null);
            return;
          }
          if (active && controller === nextController) setStatus(null);
        })
        .finally(() => {
          if (controller === nextController && timeoutId !== null) {
            clearTimeout(timeoutId);
            timeoutId = null;
          }
        });
    };

    fetchStatus();
    window.addEventListener("focus", fetchStatus);
    window.addEventListener("online", fetchStatus);

    return () => {
      active = false;
      clearPending();
      window.removeEventListener("focus", fetchStatus);
      window.removeEventListener("online", fetchStatus);
    };
  }, []);

  useEffect(() => {
    if (!menuOpen) return;

    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    const handleClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };

    document.addEventListener("keydown", handleKey);
    document.addEventListener("mousedown", handleClick);
    return () => {
      document.removeEventListener("keydown", handleKey);
      document.removeEventListener("mousedown", handleClick);
    };
  }, [menuOpen]);

  const isActive = (href: string, exact?: boolean) =>
    exact ? pathname === href : pathname.startsWith(href);

  const statusDotClass =
    status === null
      ? "bg-[#ffffff] border border-black"
      : status.llm.configured
      ? "bg-[#000000] border border-black"
      : "bg-[#ffd731] border border-black";
  const statusLabel =
    status === null
      ? "Offline"
      : status.llm.configured
      ? status.llm.provider
      : "Instant";
  const statusMenuLabel =
    status === null
      ? "Offline"
      : status.llm.configured
      ? status.llm.provider
      : "Instant mode";
  const statusTitle =
    status === null
      ? "Server unreachable — click to view setup options"
      : status.llm.configured
      ? `Connected: ${status.llm.provider} (${status.llm.model})`
      : "Instant checks ready — connect an AI provider for rewrites";

  return (
    <header className="sticky top-0 z-40 w-full bg-[#ffffff] border-b border-black">
      <div className="page-container h-[72px] flex items-center justify-between gap-3">
        {/* Left: Circular PM Mark + Subtle Brand Name on xs+ */}
        <Link
          href="/"
          className="flex items-center gap-2.5 shrink-0 min-h-[44px] pr-1 group"
          aria-label="Prompt Master Home"
        >
          <span className="h-11 w-11 rounded-full bg-[#000000] text-[#ffffff] border border-black flex items-center justify-center shrink-0 font-display text-lg tracking-tight leading-none">
            PM
          </span>
          <span className="hidden sm:inline xl:inline font-display text-xl tracking-tight text-[#000000] uppercase leading-none whitespace-nowrap">
            Prompt Master
          </span>
        </Link>

        {/* Center: White 1px black-outlined Pill Nav (4px gaps) */}
        <nav
          aria-label="Primary"
          className="hidden lg:flex items-center gap-1"
        >
          {NAV_LINKS.map((link) => {
            const active = isActive(link.href, link.exact);
            return (
              <Link
                key={link.href}
                href={link.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "slush-pill px-4 text-[0.75rem]",
                  active && "slush-pill-active"
                )}
              >
                {link.label}
              </Link>
            );
          })}
        </nav>

        {/* Right: Provider Dot + Black Upload File CTA + Circular '+' Menu */}
        <div className="flex items-center gap-2 shrink-0" ref={menuRef}>
          <Link
            href="/integrations#providers"
            className="hidden xl:inline-flex items-center gap-2 h-11 px-3 rounded-full border border-black bg-[#ffffff] hover:bg-[#e9e9e9] text-[0.75rem] font-bold uppercase tracking-[0.032em] text-[#000000] whitespace-nowrap transition-colors"
            title={statusTitle}
          >
            <span
              className={cn(
                "h-2.5 w-2.5 rounded-full shrink-0",
                statusDotClass
              )}
              aria-hidden="true"
            />
            <span>{statusLabel}</span>
          </Link>

          <Link
            href="/dashboard"
            className="slush-cta px-4 sm:px-5 text-[0.75rem] uppercase"
          >
            <span className="hidden xs:inline">Upload File</span>
            <span className="xs:hidden">Upload</span>
          </Link>

          {clerkEnabled && (
            <div className="hidden sm:flex items-center">
              <ClerkAuthButton />
            </div>
          )}

          {/* Circular '+' Overflow / Quick Actions Menu */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setMenuOpen((open) => !open)}
              className={cn(
                "h-11 w-11 rounded-full border border-black inline-flex items-center justify-center transition-colors cursor-pointer",
                menuOpen
                  ? "bg-[#000000] text-[#ffffff]"
                  : "bg-[#ffffff] text-[#000000] hover:bg-[#e9e9e9]"
              )}
              aria-label={menuOpen ? "Close quick menu" : "Open quick menu"}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
            >
              {menuOpen ? (
                <X className="h-5 w-5" aria-hidden="true" />
              ) : (
                <Plus className="h-5 w-5" aria-hidden="true" />
              )}
            </button>

            {menuOpen && (
              <div
                role="menu"
                aria-label="Quick actions"
                className="absolute right-0 mt-2 w-72 slush-card bg-[#ffffff] p-2 z-50"
              >
                <div className="px-3 py-2 border-b border-black flex items-center justify-between gap-2">
                  <span className="text-[0.75rem] font-bold uppercase tracking-[0.032em] text-[#000000]">
                    Quick Actions
                  </span>
                  <Link
                    href="/integrations#providers"
                    onClick={() => setMenuOpen(false)}
                    className="inline-flex items-center gap-1.5 text-tier-caption font-medium text-[#000000]"
                  >
                    <span
                      className={cn("h-2 w-2 rounded-full", statusDotClass)}
                      aria-hidden="true"
                    />
                    <span>{statusMenuLabel}</span>
                  </Link>
                </div>

                <div className="py-1 flex flex-col gap-1">
                  {QUICK_MENU_LINKS.map((item) => {
                    const Icon = item.icon;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        role="menuitem"
                        onClick={() => setMenuOpen(false)}
                        className="flex items-center justify-between gap-2 px-3 min-h-[44px] rounded-[14px] text-tier-small font-semibold text-[#000000] hover:bg-[#dceeff] transition-colors"
                      >
                        <span className="inline-flex items-center gap-2.5">
                          <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                          <span>{item.label}</span>
                        </span>
                        <ArrowUpRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      </Link>
                    );
                  })}
                </div>

                {clerkEnabled && (
                  <div className="pt-2 mt-1 border-t border-black px-2 pb-1 sm:hidden flex justify-start">
                    <ClerkAuthButton />
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Responsive Mobile/Tablet Horizontal Pill Strip (44px tap targets) */}
      <nav
        aria-label="Mobile primary"
        className="lg:hidden border-t border-black bg-[#ffffff] overflow-x-auto"
      >
        <div className="page-container py-2 flex items-center gap-1.5 w-max min-w-full">
          {NAV_LINKS.map((link) => {
            const active = isActive(link.href, link.exact);
            return (
              <Link
                key={link.href}
                href={link.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "slush-pill px-4 text-[0.75rem] shrink-0",
                  active && "slush-pill-active"
                )}
              >
                {link.label}
              </Link>
            );
          })}
        </div>
      </nav>
    </header>
  );
}
