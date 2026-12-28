"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";

const RAW_API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

const HEALTH_URL = `${RAW_API_BASE_URL.replace(/\/+$/, "").replace(
  /\/api\/v1$/,
  ""
)}/health`;

const FETCH_TIMEOUT_MS = 20_000;
const COLD_START_RETRY_DELAY_MS = 3_000;

type BackendStatus = "checking" | "ready" | "offline";

async function pingHealth(): Promise<void> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    const res = await fetch(HEALTH_URL, { signal: controller.signal });
    if (!res.ok) throw new Error(`Health check returned ${res.status}`);
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Non-blocking backend probe: renders the app immediately so users are never
 * trapped on a splash screen, retries once silently for cold starts, and shows
 * a crisp Slush banner only if the API still cannot be reached.
 */
export function BackendGate({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<BackendStatus>("checking");
  const [retrying, setRetrying] = useState(false);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    let active = true;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;

    pingHealth()
      .then(() => {
        if (active && mountedRef.current) setStatus("ready");
      })
      .catch(() => {
        if (!active || !mountedRef.current) return;
        retryTimer = setTimeout(() => {
          pingHealth()
            .then(() => {
              if (active && mountedRef.current) setStatus("ready");
            })
            .catch(() => {
              if (active && mountedRef.current) setStatus("offline");
            });
        }, COLD_START_RETRY_DELAY_MS);
      });

    return () => {
      active = false;
      mountedRef.current = false;
      if (retryTimer !== null) clearTimeout(retryTimer);
    };
  }, []);

  const handleRetry = useCallback(async () => {
    setRetrying(true);
    try {
      await pingHealth();
      if (mountedRef.current) setStatus("ready");
    } catch {
      if (mountedRef.current) setStatus("offline");
    } finally {
      if (mountedRef.current) setRetrying(false);
    }
  }, []);

  return (
    <>
      {status === "offline" && (
        <div className="bg-[#ffffff] border-b border-black px-4 py-2.5">
          <div
            role="status"
            aria-live="polite"
            className="max-w-[1440px] mx-auto flex flex-wrap items-center justify-center gap-3 rounded-2xl border border-black bg-[#ffd731] text-[#000000] py-2.5 px-4 text-tier-small"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="font-medium">
              Unable to reach the Prompt Master server right now. Check your connection and try again.
            </span>
            <button
              type="button"
              onClick={handleRetry}
              disabled={retrying}
              className="slush-ghost min-h-[44px] px-4 text-[0.75rem] uppercase cursor-pointer"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${retrying ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
              {retrying ? "Checking" : "Retry"}
            </button>
          </div>
        </div>
      )}
      {children}
    </>
  );
}
