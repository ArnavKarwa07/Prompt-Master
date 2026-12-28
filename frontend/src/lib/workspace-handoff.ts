/**
 * Cross-page handoff, URL-hash state sharing, and guest local history helpers.
 * Zero dependencies, strict TypeScript, SSR-safe, resilient to private mode / quota errors.
 */

export type HandoffTarget = "workbench" | "builder" | "compare" | "templates";

export interface WorkspaceHandoffPayload {
  prompt?: string;
  objective?: string;
  taskType?: string;
  rubricId?: string;
  candidateA?: string;
  candidateB?: string;
  candidateLabel?: string;
  templateId?: string;
  variables?: Record<string, string>;
  notes?: string;
  source?: HandoffTarget | "history";
  createdAt?: string;
}

export interface GuestHistoryItem {
  id: string;
  prompt: string;
  objective?: string;
  optimizedPrompt?: string;
  score?: number;
  mode?: string;
  createdAt: string;
}

const HANDOFF_KEY_PREFIX = "pm:handoff:v1:";
const GUEST_HISTORY_KEY = "pm:guest-history:v1";
const SHARE_HASH_PREFIX = "#pm=";
const MAX_SHARE_BYTES = 24 * 1024;
const MAX_GUEST_HISTORY = 20;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function getSessionStorage(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

function getLocalStorage(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

// ============ Session Handoff ============

export function setHandoff(
  target: HandoffTarget,
  payload: WorkspaceHandoffPayload
): boolean {
  const storage = getSessionStorage();
  if (!storage) return false;
  try {
    const entry: WorkspaceHandoffPayload = {
      ...payload,
      createdAt: payload.createdAt ?? new Date().toISOString(),
    };
    storage.setItem(`${HANDOFF_KEY_PREFIX}${target}`, JSON.stringify(entry));
    return true;
  } catch {
    return false;
  }
}

const VALID_HANDOFF_SOURCES = new Set<WorkspaceHandoffPayload["source"]>([
  "workbench",
  "builder",
  "compare",
  "templates",
  "history",
]);

const STRING_HANDOFF_KEYS = [
  "prompt",
  "objective",
  "taskType",
  "rubricId",
  "candidateA",
  "candidateB",
  "candidateLabel",
  "templateId",
  "notes",
  "createdAt",
] as const;

export function sanitizeHandoffPayload(
  raw: Record<string, unknown>
): WorkspaceHandoffPayload | null {
  const out: WorkspaceHandoffPayload = {};

  for (const key of STRING_HANDOFF_KEYS) {
    const val = raw[key];
    if (typeof val === "string") {
      out[key] = val;
    }
  }

  if (isRecord(raw.variables)) {
    const vars: Record<string, string> = {};
    for (const [k, v] of Object.entries(raw.variables)) {
      if (typeof v === "string") {
        vars[k] = v;
      }
    }
    if (Object.keys(vars).length > 0) {
      out.variables = vars;
    }
  }

  if (
    typeof raw.source === "string" &&
    VALID_HANDOFF_SOURCES.has(raw.source as WorkspaceHandoffPayload["source"])
  ) {
    out.source = raw.source as WorkspaceHandoffPayload["source"];
  }

  const hasContent =
    out.prompt !== undefined ||
    out.objective !== undefined ||
    out.taskType !== undefined ||
    out.rubricId !== undefined ||
    out.candidateA !== undefined ||
    out.candidateB !== undefined ||
    out.candidateLabel !== undefined ||
    out.templateId !== undefined ||
    out.variables !== undefined ||
    out.notes !== undefined;

  return hasContent ? out : null;
}

export function consumeHandoff(
  target: HandoffTarget
): WorkspaceHandoffPayload | null {
  const storage = getSessionStorage();
  if (!storage) return null;
  const key = `${HANDOFF_KEY_PREFIX}${target}`;
  try {
    const raw = storage.getItem(key);
    if (!raw) return null;
    storage.removeItem(key);
    const parsed: unknown = JSON.parse(raw);
    return isRecord(parsed) ? sanitizeHandoffPayload(parsed) : null;
  } catch {
    try {
      storage.removeItem(key);
    } catch {
      // ignore storage cleanup errors
    }
    return null;
  }
}

// ============ URL-Hash Share Encoder / Decoder ============

function utf8ToBase64Url(str: string): string {
  const bytes = new TextEncoder().encode(str);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function base64UrlToUtf8(base64Url: string): string {
  const normalized = base64Url.replace(/-/g, "+").replace(/_/g, "/");
  const paddingLen = (4 - (normalized.length % 4)) % 4;
  const padded = normalized + "=".repeat(paddingLen);
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  if (bytes.byteLength > MAX_SHARE_BYTES) {
    throw new Error("Share payload exceeds maximum allowed size");
  }
  return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
}

/**
 * Encode a handoff payload into a URL hash fragment (`#pm=<base64url>`).
 * Returns `null` if the UTF-8 JSON exceeds the 24 KB decoded safety limit.
 */
export function encodeShareState(
  payload: WorkspaceHandoffPayload
): string | null {
  try {
    const json = JSON.stringify(payload);
    const byteLength = new TextEncoder().encode(json).byteLength;
    if (byteLength > MAX_SHARE_BYTES) {
      return null;
    }
    return `${SHARE_HASH_PREFIX}${utf8ToBase64Url(json)}`;
  } catch {
    return null;
  }
}

/**
 * Decode a `#pm=<base64url>` URL hash fragment back into a payload.
 * Returns `null` on missing prefix, malformed data, non-object JSON, or
 * payloads exceeding the 24 KB decoded safety limit.
 */
export function decodeShareState(
  hash: string
): WorkspaceHandoffPayload | null {
  if (!hash || typeof hash !== "string") return null;
  const trimmed = hash.trim();
  let encoded: string | null = null;
  if (trimmed.startsWith(SHARE_HASH_PREFIX)) {
    encoded = trimmed.slice(SHARE_HASH_PREFIX.length);
  } else if (trimmed.startsWith("pm=")) {
    encoded = trimmed.slice(3);
  }
  if (!encoded) return null;

  // Reject grossly oversized encoded strings before decoding (~4/3 expansion).
  const maxEncodedChars = Math.ceil((MAX_SHARE_BYTES * 4) / 3) + 16;
  if (encoded.length > maxEncodedChars) return null;

  if (!/^[A-Za-z0-9_-]+=*$/.test(encoded)) return null;

  try {
    const json = base64UrlToUtf8(encoded);
    const parsed: unknown = JSON.parse(json);
    return isRecord(parsed) ? sanitizeHandoffPayload(parsed) : null;
  } catch {
    return null;
  }
}

// ============ Guest Local History Store ============

export function loadGuestHistory(): GuestHistoryItem[] {
  const storage = getLocalStorage();
  if (!storage) return [];
  try {
    const raw = storage.getItem(GUEST_HISTORY_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(
        (item): item is GuestHistoryItem =>
          isRecord(item) &&
          typeof item.id === "string" &&
          typeof item.prompt === "string" &&
          typeof item.createdAt === "string"
      )
      .slice(0, MAX_GUEST_HISTORY);
  } catch {
    return [];
  }
}

function makeHistoryId(): string {
  if (
    typeof crypto !== "undefined" &&
    typeof crypto.randomUUID === "function"
  ) {
    return crypto.randomUUID();
  }
  return `gh_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

export function saveGuestHistoryItem(
  item: Omit<GuestHistoryItem, "id" | "createdAt"> & {
    id?: string;
    createdAt?: string;
  }
): GuestHistoryItem[] {
  const existing = loadGuestHistory();
  const nextItem: GuestHistoryItem = {
    ...item,
    id: item.id ?? makeHistoryId(),
    createdAt: item.createdAt ?? new Date().toISOString(),
  };

  const next = [
    nextItem,
    ...existing.filter((entry) => entry.id !== nextItem.id),
  ].slice(0, MAX_GUEST_HISTORY);

  const storage = getLocalStorage();
  if (storage) {
    try {
      storage.setItem(GUEST_HISTORY_KEY, JSON.stringify(next));
    } catch {
      // Ignore quota / privacy-mode write failures; still return updated list.
    }
  }
  return next;
}

export function clearGuestHistory(): void {
  const storage = getLocalStorage();
  if (!storage) return;
  try {
    storage.removeItem(GUEST_HISTORY_KEY);
  } catch {
    // Ignore storage removal errors.
  }
}
