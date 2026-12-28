import type { Metadata } from "next";
import Script from "next/script";
import { Antonio, Inter, JetBrains_Mono } from "next/font/google";
import { ClerkProvider } from "@clerk/nextjs";
import { Toaster } from "sonner";
import { ErrorBoundary } from "@/components/error-boundary";
import { BackendGate } from "@/components/backend-gate";
import { ClerkStatusProvider } from "@/components/clerk-status";
import { isClerkServerConfigured } from "@/lib/auth-config";
import "./globals.css";

export const dynamic = "force-dynamic";

const antonio = Antonio({
  variable: "--font-antonio",
  subsets: ["latin"],
  weight: ["700"],
});

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

const jetbrainsMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin"],
  weight: ["400", "500", "700"],
});

export const metadata: Metadata = {
  title: {
    default: "Prompt Master — Prompt Engineering Toolkit",
    template: "%s | Prompt Master",
  },
  description:
    "Write, lint, evaluate, compare, and test LLM prompts using one shared engine across the web workbench, MCP server, Agent Skill, and CLI.",
  icons: {
    icon: [
      { url: "/icon.svg", type: "image/svg+xml" },
      { url: "/favicon.ico", sizes: "32x32" },
    ],
    shortcut: "/favicon.ico",
    apple: "/apple-icon.png",
  },
  openGraph: {
    title: "Prompt Master — Prompt Engineering Toolkit",
    description:
      "Write, check, score, compare, and ship sharper LLM prompts from one toolkit across the web, MCP, and CLI.",
    type: "website",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const rawGaId = process.env.NEXT_PUBLIC_GA_ID;
  const gaId = rawGaId && /^G-[A-Z0-9]+$/i.test(rawGaId) ? rawGaId : null;
  const clerkEnabled = isClerkServerConfigured();

  const html = (
    <html
      lang="en"
      className={`${antonio.variable} ${inter.variable} ${jetbrainsMono.variable}`}
    >
      <head />
      <body className="font-sans antialiased min-h-[100svh] bg-[#ffffff] text-[#000000]">
        {gaId && (
          <>
            <Script
              src={`https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(gaId)}`}
              strategy="afterInteractive"
            />
            <Script id="google-analytics" strategy="afterInteractive">
              {`window.dataLayer = window.dataLayer || [];
function gtag(){dataLayer.push(arguments);}
gtag('js', new Date());
gtag('config', ${JSON.stringify(gaId)});`}
            </Script>
          </>
        )}
        <ClerkStatusProvider enabled={clerkEnabled}>
          <ErrorBoundary>
            <BackendGate>{children}</BackendGate>
          </ErrorBoundary>
        </ClerkStatusProvider>
        <Toaster
          position="top-right"
          theme="light"
          closeButton
          toastOptions={{
            duration: 4500,
            style: {
              background: "#ffffff",
              border: "1px solid #000000",
              borderRadius: "20px",
              color: "#000000",
              boxShadow: "none",
            },
          }}
        />
      </body>
    </html>
  );

  return clerkEnabled ? <ClerkProvider>{html}</ClerkProvider> : html;
}
