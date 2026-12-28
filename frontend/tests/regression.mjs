/**
 * Zero-dependency frontend regression test suite (Node 20+/24+ built-in runner).
 * Run with: node --test tests/regression.mjs
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const FRONTEND_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const SRC_DIR = path.join(FRONTEND_DIR, "src");

function walkFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walkFiles(full));
    else if (/\.(ts|tsx|css)$/.test(entry.name)) out.push(full);
  }
  return out;
}

test("middleTruncateFilename preserves prefix, suffix, and extension", async () => {
  const { middleTruncateFilename } = await import("../src/lib/format.ts");
  assert.equal(middleTruncateFilename("short.md", 32), "short.md");
  const longName = "very_long_billing_escalation_policy_document_2026_final_v2.pdf";
  const truncated = middleTruncateFilename(longName, 28);
  assert.ok(truncated.length <= 28, `expected <= 28 chars, got ${truncated.length}: ${truncated}`);
  assert.ok(truncated.endsWith(".pdf"), `expected .pdf suffix, got ${truncated}`);
  assert.ok(truncated.includes("…"), "expected ellipsis");
  assert.equal(middleTruncateFilename("", 20), "");
});

test("auth-config rejects placeholders and enforces server pk+sk parity", async () => {
  const prevPub = process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;
  const prevSec = process.env.CLERK_SECRET_KEY;
  try {
    process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY = "pk_test_realish_value_123";
    process.env.CLERK_SECRET_KEY = "";
    const mod1 = await import(`../src/lib/auth-config.ts?t=${Date.now()}_1`);
    assert.equal(mod1.isClerkServerConfigured(), false, "pk without sk must be false");

    process.env.CLERK_SECRET_KEY = "your_clerk_secret_key";
    const mod2 = await import(`../src/lib/auth-config.ts?t=${Date.now()}_2`);
    assert.equal(mod2.isClerkServerConfigured(), false, "placeholder sk must be false");

    process.env.CLERK_SECRET_KEY = "sk_test_realish_value_456";
    const mod3 = await import(`../src/lib/auth-config.ts?t=${Date.now()}_3`);
    assert.equal(mod3.isClerkServerConfigured(), true, "valid pk + sk must be true");

    process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY = "pk_test_your_clerk_publishable_key";
    const mod4 = await import(`../src/lib/auth-config.ts?t=${Date.now()}_4`);
    assert.equal(mod4.isClerkServerConfigured(), false, "placeholder pk must be false");
  } finally {
    if (prevPub === undefined) delete process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY;
    else process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY = prevPub;
    if (prevSec === undefined) delete process.env.CLERK_SECRET_KEY;
    else process.env.CLERK_SECRET_KEY = prevSec;
  }
});

test("api.ts retries safe GETs only, never retries non-idempotent POST/DELETE, and parses FastAPI errors", async () => {
  const { api } = await import("../src/lib/api.ts");
  const originalFetch = globalThis.fetch;
  try {
    // 1. POST failure must execute EXACTLY once (0 automatic retries)
    let postCalls = 0;
    globalThis.fetch = async () => {
      postCalls += 1;
      throw new TypeError("Simulated network drop");
    };
    await assert.rejects(() => api.lintPrompt("hello"), /Network error|fetch|Simulated/i);
    assert.equal(postCalls, 1, "non-idempotent POST must not retry automatically");

    // 2. GET transient network failure retries up to 2 times and succeeds
    let getCalls = 0;
    globalThis.fetch = async () => {
      getCalls += 1;
      if (getCalls === 1) throw new TypeError("Temporary drop");
      return new Response(JSON.stringify({ templates: [], count: 0 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    };
    const listRes = await api.listTemplates();
    assert.equal(listRes.count, 0);
    assert.equal(getCalls, 2, "safe GET should retry transient failure");

    // 3. FastAPI 503 string detail and 422 array detail are surfaced cleanly
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: "Set GEMINI_API_KEY in backend/.env" }), {
        status: 503,
        headers: { "Content-Type": "application/json" },
      });
    await assert.rejects(() => api.improvePrompt({ prompt: "test" }), /GEMINI_API_KEY/);

    globalThis.fetch = async () =>
      new Response(JSON.stringify({ detail: [{ msg: "Field required" }] }), {
        status: 422,
        headers: { "Content-Type": "application/json" },
      });
    await assert.rejects(() => api.lintPrompt(" "), /Field required/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("Slush design invariants, zero dead /playground links, and zero leaked secret patterns", () => {
  const files = walkFiles(SRC_DIR);
  assert.ok(files.length >= 20, "expected full src tree");

  const forbidden = [
    { name: "dead /playground link", re: /href=["']\/playground["']/ },
    { name: "legacy paper-sheet class", re: /\bpaper-sheet\b/ },
    { name: "legacy terracotta CTA", re: /\bbtn-terracotta\b/ },
    { name: "CSS gradient", re: /\b(bg-gradient-|bg-linear-|linear-gradient\(|radial-gradient\()/ },
    { name: "non-none box-shadow utility", re: /\bshadow-(?!none\b)(sm|md|lg|xl|2xl|inner)\b/ },
    { name: "raw dangerouslySetInnerHTML", re: /dangerouslySetInnerHTML/ },
    { name: "real-looking Gemini key", re: /AIza[0-9A-Za-z_-]{20,}/ },
    { name: "real-looking Groq key", re: /gsk_[A-Za-z0-9]{15,}/ },
    { name: "real-looking OpenAI key", re: /sk-[A-Za-z0-9]{20,}/ },
    { name: "JWT token", re: /eyJhbGciOi/ },
    { name: "GCP project ID literal", re: /gen-lang-client-\d{6,}/ },
  ];

  const violations = [];
  for (const file of files) {
    const content = fs.readFileSync(file, "utf-8");
    const rel = path.relative(FRONTEND_DIR, file);
    for (const rule of forbidden) {
      if (rule.re.test(content)) {
        violations.push(`${rel}: ${rule.name}`);
      }
    }
  }
  assert.deepEqual(violations, [], `Found forbidden patterns:\n${violations.join("\n")}`);

  // Confirm badge.tsx does not map semantic `success` to Mint Pop #55db9c
  const badgeSrc = fs.readFileSync(path.join(SRC_DIR, "components", "ui", "badge.tsx"), "utf-8");
  assert.doesNotMatch(badgeSrc, /success:\s*["'][^"']*#55db9c/i);
});
