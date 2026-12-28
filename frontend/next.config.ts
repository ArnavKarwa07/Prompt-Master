import type { NextConfig } from "next";

const isDev = process.env.NODE_ENV !== "production";

function parseOrigin(rawUrl: string | undefined): string | null {
  if (!rawUrl) return null;
  try {
    return new URL(rawUrl).origin;
  } catch {
    return null;
  }
}

function buildContentSecurityPolicy(): string {
  const apiOrigin = parseOrigin(process.env.NEXT_PUBLIC_API_URL);
  const rawGaId = process.env.NEXT_PUBLIC_GA_ID;
  const hasGa = Boolean(rawGaId && /^G-[A-Z0-9]+$/i.test(rawGaId));

  const scriptSrc = new Set<string>([
    "'self'",
    // Next.js emits inline runtime/hydration scripts; keep 'unsafe-inline'
    // until nonce-based CSP middleware is introduced.
    "'unsafe-inline'",
    "https://*.clerk.accounts.dev",
    "https://*.clerk.com",
    "https://challenges.cloudflare.com",
  ]);
  if (isDev) {
    scriptSrc.add("'unsafe-eval'");
  }
  if (hasGa) {
    scriptSrc.add("https://www.googletagmanager.com");
  }

  const connectSrc = new Set<string>([
    "'self'",
    "https://*.clerk.accounts.dev",
    "https://*.clerk.com",
    "https://clerk-telemetry.com",
  ]);
  if (apiOrigin) {
    connectSrc.add(apiOrigin);
  } else {
    connectSrc.add("https://prompt-master-tbkm.onrender.com");
  }
  if (isDev) {
    connectSrc.add("http://localhost:8000");
    connectSrc.add("http://127.0.0.1:8000");
    connectSrc.add("ws://localhost:*");
    connectSrc.add("ws://127.0.0.1:*");
  }
  if (hasGa) {
    connectSrc.add("https://www.google-analytics.com");
    connectSrc.add("https://*.google-analytics.com");
    connectSrc.add("https://*.analytics.google.com");
  }

  const directives = [
    "default-src 'self'",
    `script-src ${Array.from(scriptSrc).join(" ")}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: https://img.clerk.com",
    "font-src 'self' data:",
    `connect-src ${Array.from(connectSrc).join(" ")}`,
    "frame-src 'self' https://challenges.cloudflare.com https://*.clerk.accounts.dev https://*.clerk.com",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ];
  if (!isDev) {
    directives.push("upgrade-insecure-requests");
  }

  return directives.join("; ");
}

const securityHeaders = [
  {
    key: "Content-Security-Policy",
    value: buildContentSecurityPolicy(),
  },
  {
    key: "X-Content-Type-Options",
    value: "nosniff",
  },
  {
    key: "X-Frame-Options",
    value: "DENY",
  },
  {
    key: "Cross-Origin-Opener-Policy",
    value: "same-origin-allow-popups",
  },
  {
    key: "Referrer-Policy",
    value: "strict-origin-when-cross-origin",
  },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=()",
  },
  ...(isDev
    ? []
    : [
        {
          key: "Strict-Transport-Security",
          value: "max-age=31536000; includeSubDomains",
        },
      ]),
];

const nextConfig: NextConfig = {
  reactCompiler: true,
  poweredByHeader: false,
  productionBrowserSourceMaps: false,

  // Turbopack configuration
  turbopack: {
    root: __dirname,
  },

  async headers() {
    return [
      {
        source: "/(.*)",
        headers: securityHeaders,
      },
    ];
  },
};

export default nextConfig;
