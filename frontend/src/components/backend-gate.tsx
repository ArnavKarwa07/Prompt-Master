"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { AlertTriangle, Loader2, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";

const COLD_START_RETRY_DELAY_MS = 3_000;
const WAKING_NOTICE_DELAY_MS = 4_000;

type BackendStatus = "checking" | "ready" | "offline";

/**
 * Non-blocking backend probe: renders the app immediately so users are never
 * trapped on a splash screen, retries once silently for cold starts, and shows
 * a crisp Slush banner only if the API still cannot be reached.
 */
export function BackendGate({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<BackendStatus>("checking");
  const [showWaking, setShowWaking] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    let active = true;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    const controller = new AbortController();

    const wakingTimer = setTimeout(() => {
      if (active && mountedRef.current) setShowWaking(true);
    }, WAKING_NOTICE_DELAY_MS);

    api
      .healthCheck(controller.signal)
      .then(() => {
        if (active && mountedRef.current) {
          setStatus("ready");
          setShowWaking(false);
        }
      })
      .catch(() => {
        if (!active || !mountedRef.current) return;
        retryTimer = setTimeout(() => {
          api
            .healthCheck(controller.signal)
            .then(() => {
              if (active && mountedRef.current) {
                setStatus("ready");
                setShowWaking(false);
              }
            })
            .catch(() => {
              if (active && mountedRef.current) {
                setStatus("offline");
                setShowWaking(false);
              }
            });
        }, COLD_START_RETRY_DELAY_MS);
      });

    return () => {
      active = false;
      mountedRef.current = false;
      controller.abort();
      clearTimeout(wakingTimer);
      if (retryTimer !== null) clearTimeout(retryTimer);
    };
  }, []);

  const handleRetry = useCallback(async () => {
    setRetrying(true);
    try {
      await api.healthCheck();
      if (mountedRef.current) {
        setStatus("ready");
        setShowWaking(false);
      }
    } catch {
      if (mountedRef.current) setStatus("offline");
    } finally {
      if (mountedRef.current) setRetrying(false);
    }
  }, []);

  return (
    <>
      {status === "checking" && showWaking && (
        <div className="bg-[#ffffff] border-b border-black px-4 py-2">
          <div
            role="status"
            aria-live="polite"
            className="max-w-[1440px] mx-auto flex items-center justify-center gap-2 rounded-full border border-black bg-[#e9e9e9] text-[#000000] py-1.5 px-4 text-tier-caption font-medium"
          >
            <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" aria-hidden="true" />
            <span>Backend waking up… (local linting still works instantly)</span>
          </div>
        </div>
      )}
      {status === "offline" && (
        <div className="bg-[#ffffff] border-b border-black px-4 py-2.5">
          <div
            role="status"
            aria-live="polite"
            className="max-w-[1440px] mx-auto flex flex-wrap items-center justify-center gap-3 rounded-2xl border border-black bg-[#ffd731] text-[#000000] py-2.5 px-4 text-tier-small"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="font-medium">
              Backend server is currently unreachable — local lint and export still work offline.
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
