# Release Notes — `staging` → `main` (v2.0.0-staging)

PR-ready summary for merging branch `staging` into `main`. See [../CHANGELOG.md](../CHANGELOG.md) for the chronological entry, [migration-notes.md](migration-notes.md) for upgrade steps, and [deployment.md](deployment.md) for hosting instructions.

---

## Summary

This release transforms Prompt Master from a single-provider prompt optimizer into a shared **LLM Engineering Toolkit** (`promptmaster`) powering four interfaces — the **FastAPI API**, **CLI**, **MCP Server (SDK v2)**, and **portable Agent Skill** — alongside a **70% Slush** flat sticker-on-pastel-paper redesign of the Next.js 16 web playground, free-tier OpenAI-compatible LLM provider presets (defaulting to Google Gemini `gemini-3.5-flash-lite`), adversarial review security/reliability fixes (Rounds 1–2), and deployment hardening.

---

## What Changed

### 1. Shared Toolkit, MCP Server & Agent Skill
- Core engine at `backend/promptmaster/` runs deterministic linting, structured prompt construction, 14 versioned templates, 7 evaluation rubrics, and lexical TF-IDF search across 9 sourced knowledge docs **with zero LLM API key and no vector database**.
- Official MCP Python SDK v2 server (`promptmaster-mcp`) supporting local `stdio` and stateless remote Streamable HTTP (`/mcp`, optional `MCP_AUTH_TOKEN` Bearer auth): **9 tools**, **12 resources** (including `promptmaster://knowledge/multimodal-prompting`), and **6 prompts**.
- `HealthCheckASGIMiddleware` exposes unauthenticated `GET`/`HEAD /health` returning HTTP `200` unconditionally for hosting probes, separate from `BearerAuthASGIMiddleware` on `/mcp`.
- Canonical Agent Skill at `.agents/skills/prompt-master/`; `scripts/validate_prompt.py` resolves `backend/` automatically to run `promptmaster_core` inside the repo (with zero-dependency fallback).
- Updated `examples/mcp/codex.config.toml` off retired models and fixed relative links in `docs/integrations/README.md`.

### 2. Web Playground Redesign (70% Slush)
- Flat inflatable sticker-on-pastel-paper visual system: `#dceeff`, `#ffffff`, `#cccccc`, `1px solid #000000` outlines, `20px` / `36px` cards, `1600px` pill controls, zero gradients, zero box-shadows, grainy `#4da2ff` tubular ribbon SVG (`SlushRibbon`), flush top black marquee (`MarqueeStrip`), `Antonio` + `Inter` + `JetBrains_Mono`, and a 6-color sticker palette (`#4da2ff`, `#55db9c`, `#e9ccff`, `#fb4903`, `#ffd731`, `#5c4ade`).
- New toolkit routes (`/builder`, `/compare`, `/templates`, `/integrations`) alongside the primary workbench at `/`. Dead `/playground` links updated to `/#workbench`.
- **Preserved** authenticated **Projects & Context File Upload** workflow at `/dashboard`.

### 3. Free & OpenAI-Compatible LLM Presets
- Recommended free default: **Google AI Studio (`GEMINI_API_KEY`, `gemini-3.5-flash-lite`)** — use an `AIza...` API key, **not** a Google Cloud Project ID. **Privacy caveat:** AI Studio's free tier may use submitted prompts to improve Google models; avoid sending confidential, regulated, or PII data.
- Additional presets: **OpenRouter** (`deepseek/deepseek-r1:free`), **Groq** (`openai/gpt-oss-120b` / `openai/gpt-oss-20b` — Groq retired Llama 3.1/3.3 free/dev tiers in Aug 2026), **Cerebras**, **Mistral**, **NVIDIA NIM**, and zero-key local **Ollama**.
- Legacy `/api/v1/prompts/optimize` uses `promptmaster.providers` (OpenAI-compatible `httpx` adapter) inside the standalone LangGraph `StateGraph` (retired `langchain-openai` / `langchain-groq`).
- `OPENAI_API_KEY` is **not** implicitly promoted to a chat LLM, preventing accidental chat billing when configured only for embeddings.

### 4. Security & Reliability Fixes (Adversarial Reviews Rounds 1–2)
- `.env` loading across FastAPI (`backend/app/main.py` + `Settings.build_toolkit_env()`) and standalone CLI/MCP (`load_env_file`) using `override=False` so process env vars always win.
- Streaming **1 MB chunk** upload reader in `backend/app/api/routes/projects.py` returning HTTP `413` on oversized uploads.
- `NEXT_PUBLIC_GA_ID` validation (`/^G-[A-Z0-9]+$/i`) and `JSON.stringify` serialization in `frontend/src/app/layout.tsx` to mitigate XSS.
- `ApiClient` (`frontend/src/lib/api.ts`) adds `AbortController` timeouts (`15s` default, `60s` long) and **`0` automatic retries on non-idempotent mutations** (`2` retries on `GET`/`HEAD` network errors).
- Clerk server/client parity via `isClerkServerConfigured()` (`frontend/src/lib/auth-config.ts`) and `ClerkStatusProvider` (`frontend/src/components/clerk-status.tsx`).
- Request-id race/unmount guards on frontend requests and ESLint fix in `frontend/src/components/score-indicator.tsx`.
- `openai_compat.py` decouples the `response_format` downgrade retry from `LLM_MAX_RETRIES`.
- `BaseAgent` and `Supervisor` cache LLM instances keyed by active provider configuration while keeping mock injection working in tests.
- `POST /api/v1/prompts/analyze-only` returns HTTP `503` when no LLM API key is configured.

### 5. Deployment Hardening
- Multi-stage non-root `backend/Dockerfile` (`python:3.11-slim`, `appuser`, `PORT` env support, `exec` PID-1 forwarding, `/health` `HEALTHCHECK`) and tightened `backend/.dockerignore`.
- Updated `backend/render.yaml` Blueprint (`LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-3.5-flash-lite`, `sync: false` on secrets, Groq `openai/gpt-oss-120b` fallback).
- Added security headers in `frontend/next.config.ts` (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Strict-Transport-Security`, `poweredByHeader: false`, `productionBrowserSourceMaps: false`) and created `frontend/.env.example`.

---

## Verification Performed

### Local Automated Tests (Verified)
- Command: `backend\venv\Scripts\pytest.exe -v backend\tests`
- Result: **173 passed, 0 failed** (including core engine, free providers, MCP, CLI, Agent Skill, backend API/RAG/security, and cross-language linter parity tests)

### Not Verified in This Environment
- **Live LLM API execution:** No Gemini API key is configured locally; live Gemini responses were not tested.
- **Docker build & remote hosting / HTTPS:** `docker build`, Render/Vercel deployment, TLS termination, and live `/health` or `/mcp` probes against a hosted URL were not executed.
- **Live Clerk / Supabase integration:** Real Clerk and Supabase keys are not configured locally.
- **Browser visual screenshots:** Chrome DevTools visual screenshots were unavailable (`DevToolsActivePort` missing).

---

## Breaking & Configuration Notes

- **Groq retired Llama 3.1/3.3 free/dev tiers (Aug 2026):** Update any explicit `LLM_MODEL`, `PRIMARY_MODEL`, or `SECONDARY_MODEL` referencing Llama 3.1/3.3 on Groq to `openai/gpt-oss-120b` / `openai/gpt-oss-20b`, or migrate to Gemini `gemini-3.5-flash-lite`. See [migration-notes.md](migration-notes.md).
- **`OPENAI_API_KEY` opt-in:** If you previously relied on an implicit OpenAI chat key, set `LLM_PROVIDER=openai` explicitly.
- **Clerk requires both keys:** Server-side auth (`isClerkServerConfigured()`) enables Clerk only when both `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` (`pk_...`) and `CLERK_SECRET_KEY` (`sk_...`) are valid non-placeholder values.
- **Explicit `CORS_ORIGINS` required in staging/production:** `backend/app/core/config.py` defaults still include localhost origins and legacy hostnames even when `DEBUG=false`; always set `CORS_ORIGINS` to your exact frontend origin(s).
- **Route rename:** Update any bookmarks or external links pointing to `/playground` to `/#workbench`.
- **Packaging context caveat:** `backend/pyproject.toml` references `readme = "../README.md"`, so Docker/Render builds with `rootDir: backend` install from `requirements.txt` rather than `pip install .`.
- **Database safety:** Do **not** run `supabase/reset-db.sql` on a database with user data. For companion web app schema upgrades, use the non-destructive [`../supabase/migration-v2.sql`](../supabase/migration-v2.sql) (see [database-migration-notes.md](database-migration-notes.md)).

---

## Rollback Plan

1. **Backend (Render / PaaS / Docker):** Redeploy the prior healthy commit or immutable image tag and restore previous env vars if changed.
2. **Frontend (Vercel):** Use **Instant Rollback** to promote the previous healthy deployment.
3. **LLM Emergency Kill-Switch:** Remove or rotate the active LLM key (`GEMINI_API_KEY` / `GROQ_API_KEY` / `LLM_API_KEY`) and restart/redeploy. AI-assisted endpoints fail closed with HTTP `503` while static toolkit routes and `/health` stay online.
4. **Database:** If schema changes cause issues on the companion web app, restore from the pre-migration backup snapshot taken before applying `supabase/migration-v2.sql`.
5. **Credential Exposure:** Immediately revoke and rotate exposed keys at the provider dashboard (removing from Git alone does not invalidate a secret).

---

## Open External Blockers Before Production Launch

- [ ] Configure a live Gemini `AIza...` API key (or alternative provider key) in staging/production secret stores and run live end-to-end LLM smoke tests.
- [ ] Run `docker build` and container `/health` smoke test on Python 3.11 (local test venv does not execute Docker).
- [ ] Provision HTTPS/TLS termination, custom domains, and separate staging vs. production environments.
- [ ] Configure live Clerk (`pk_live_`/`sk_live_` in prod; `pk_test_`/`sk_test_` in staging) and live Supabase credentials, and verify two-user auth isolation and RLS policies.
- [ ] Explicitly set `CORS_ORIGINS` (exact frontend origin(s), no localhost/wildcards) and `NEXT_PUBLIC_API_URL` (HTTPS URL ending in `/api/v1`).
- [ ] Set `MCP_AUTH_TOKEN` if deploying the optional remote Streamable HTTP MCP server and verify `401`/`403` on `/mcp` plus `200` on `/health`.
- [ ] Add and browser-test a strict nonce-based `Content-Security-Policy` once production Clerk, API, and optional analytics origins are finalized.
- [ ] Capture visual QA screenshots of the 70% Slush UI in a real Chromium browser once DevTools is available.
- [ ] Complete Git-history secret scan (`gitleaks`), dependency audits (`pip-audit`, `npm audit`), backup/restore test, and monitoring/alerting setup listed in [deployment.md](deployment.md).
