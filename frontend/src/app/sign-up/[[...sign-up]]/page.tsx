import type { Metadata } from "next";
import Link from "next/link";
import { SignUp } from "@clerk/nextjs";
import { ArrowLeft, KeyRound } from "lucide-react";
import { isClerkServerConfigured } from "@/lib/auth-config";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Sign Up",
  description:
    "Create a Prompt Master account to save projects, attach context files, and track prompt scores.",
};

export default function SignUpPage() {
  return (
    <div className="min-h-svh bg-[#dceeff] flex flex-col">
      <header className="w-full px-4 sm:px-6 pt-5 pb-2">
        <div className="max-w-5xl mx-auto flex items-center justify-between gap-4">
          <Link
            href="/"
            className="slush-pill min-h-[44px] inline-flex items-center gap-2 rounded-full border border-black bg-white px-4 text-sm font-bold text-black hover:bg-[#e9e9e9] transition-colors"
          >
            <ArrowLeft className="w-4 h-4 shrink-0" aria-hidden="true" />
            <span>Prompt Master</span>
          </Link>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center p-4 sm:p-6">
        {!isClerkServerConfigured() ? (
          <div className="slush-card-lg bg-white border border-black rounded-[28px] p-8 sm:p-10 max-w-md w-full text-center space-y-5">
            <div className="w-14 h-14 mx-auto rounded-full border border-black bg-[#e9ccff] flex items-center justify-center">
              <KeyRound className="w-6 h-6 text-black" aria-hidden="true" />
            </div>
            <div className="space-y-2">
              <h1 className="text-2xl font-bold text-black">
                Sign-Up Isn&apos;t Enabled Yet
              </h1>
              <p className="text-sm text-black/75 leading-relaxed">
                New accounts are currently turned off on this workspace. You can
                still use the Workbench, Builder, Compare, and Templates right
                away without registering.
              </p>
            </div>
            <div className="flex flex-col sm:flex-row gap-3 pt-1">
              <Link
                href="/#workbench"
                className="slush-cta flex-1 min-h-[44px] inline-flex items-center justify-center rounded-full border border-black bg-black px-5 text-sm font-semibold text-white hover:bg-black/85 transition-colors"
              >
                Open Workbench
              </Link>
              <Link
                href="/"
                className="slush-ghost flex-1 min-h-[44px] inline-flex items-center justify-center rounded-full border border-black bg-white px-5 text-sm font-semibold text-black hover:bg-[#e9e9e9] transition-colors"
              >
                Go Home
              </Link>
            </div>
          </div>
        ) : (
          <SignUp
            appearance={{
              variables: {
                colorPrimary: "#000000",
                colorText: "#000000",
                colorTextSecondary: "#333333",
                colorBackground: "#ffffff",
                colorInputBackground: "#ffffff",
                colorInputText: "#000000",
                borderRadius: "1rem",
              },
              elements: {
                rootBox: "w-full max-w-md",
                card: "bg-white border border-black rounded-[28px] shadow-none p-6 sm:p-8",
                headerTitle: "text-2xl font-bold text-black tracking-tight",
                headerSubtitle: "text-sm text-black/70",
                socialButtonsBlockButton:
                  "min-h-[44px] rounded-full border border-black bg-white text-black hover:bg-[#e9e9e9] shadow-none font-semibold",
                formFieldLabel: "text-sm font-semibold text-black",
                formFieldInput:
                  "min-h-[44px] rounded-full border border-black bg-white text-base text-black shadow-none focus:outline-2 focus:outline-black focus:outline-offset-2",
                formButtonPrimary:
                  "min-h-[44px] rounded-full border border-black bg-black text-white hover:bg-black/85 shadow-none font-semibold text-sm",
                footerActionLink: "text-black font-bold underline underline-offset-4 hover:text-black/75",
                dividerLine: "bg-black/20",
                dividerText: "text-black/60 text-xs font-semibold uppercase",
                identityPreview: "border border-black rounded-full bg-[#dceeff]",
              },
            }}
          />
        )}
      </main>
    </div>
  );
}
