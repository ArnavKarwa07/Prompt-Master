"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { SignInButton, UserButton, useUser } from "@clerk/nextjs";
import { ChevronRight } from "lucide-react";
import { useClerkEnabled } from "@/components/clerk-status";
import { cn } from "@/lib/utils";

const NAV_LINKS = [
  { href: "/", label: "Workbench", exact: true },
  { href: "/dashboard?tab=projects", label: "Projects" },
  { href: "/builder", label: "Builder" },
  { href: "/compare", label: "Compare" },
  { href: "/templates", label: "Templates" },
  { href: "/integrations", label: "MCP & APIs" },
];

function ClerkAuthButton() {
  const { isSignedIn, isLoaded } = useUser();
  if (!isLoaded) return null;

  if (isSignedIn) {
    return (
      <UserButton
        signInUrl="/sign-in"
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

  const isActive = (href: string, exact?: boolean) => {
    const baseHref = href.split("?")[0];
    return exact ? pathname === baseHref : pathname.startsWith(baseHref);
  };

  return (
    <header className="sticky top-0 z-40 w-full bg-[#ffffff] border-b border-black">
      <div className="page-container h-[72px] flex items-center justify-between gap-3">
        {/* Left: Circular PM Mark + Brand Name */}
        <Link
          href="/"
          className="flex items-center gap-2.5 shrink-0 min-h-[44px] pr-1 group"
          aria-label="Prompt Master Home"
        >
          <span className="h-11 w-11 rounded-full bg-[#000000] text-[#ffffff] border border-black flex items-center justify-center shrink-0 font-display text-lg tracking-tight leading-none">
            PM
          </span>
          <span className="hidden sm:inline font-display text-xl tracking-tight text-[#000000] uppercase leading-none whitespace-nowrap">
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

        {/* Right: Single Black Upload File CTA + Auth */}
        <div className="flex items-center gap-2 shrink-0">
          <Link
            href="/dashboard?tab=upload"
            className="slush-cta px-4 sm:px-5 text-[0.75rem] uppercase"
          >
            <span className="hidden xs:inline">Upload File</span>
            <span className="xs:hidden">Upload</span>
          </Link>

          {clerkEnabled && (
            <div className="flex items-center">
              <ClerkAuthButton />
            </div>
          )}
        </div>
      </div>

      {/* Responsive Mobile/Tablet Horizontal Pill Strip (44px tap targets) */}
      <div className="relative lg:hidden border-t border-black bg-[#ffffff]">
        <nav
          aria-label="Mobile primary"
          className="overflow-x-auto pr-8"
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
        <div
          aria-hidden="true"
          className="pointer-events-none absolute right-0 top-0 bottom-0 w-8 bg-[#ffffff]/85 border-l border-black/15 flex items-center justify-center"
        >
          <ChevronRight className="h-4 w-4 text-[#000000]/70" />
        </div>
      </div>
    </header>
  );
}
