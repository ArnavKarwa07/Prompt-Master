# Changelog

All notable changes to Prompt Master are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions prior to `2.0.0-staging` are tracked in Git history.

## [Unreleased]

### Fixed & Hardened (Full-Stack Audit, Zero Added Cost)

- **Core linter correctness & ReDoS protection:** Fixed punctuation/heading regex boundaries (`_ROLE_CONTEXT_RE`, `_EXAMPLE_RE`, `_ERROR_HANDLING_RE`), replaced quadratic XML / `input:.*output:` regexes with linear checks, switched `_VAGUE_TERMS` to word-boundary matching, downgraded quoted defensive-injection examples to `info`/`recommendation`, tightened short-prompt `unclear_objective` scoring, and brought all 14 rendered templates to 96–100/100 with 0 issues. Shared cross-language parity fixture added at `backend/tests/fixtures/linter_parity.json`.
- **Provider, runner & MCP hardening:** Fixed single-pass template rendering in `experiments/runner.py`, surfaced actual `(provider, model)` and failover metadata across test runs/comparisons/optimization/evaluation, set `total_tokens=None` + `tokens_partial=True` on partial usage, prevented `EVAL_LLM_BASE_URL`/`TEST_LLM_BASE_URL` credential leaks, added `TOGETHER_API_KEY`, added per-event-loop pooled `httpx.AsyncClient`s with graceful lifespan shutdown, fixed `extract_json_object` string corruption, expanded `sanitize_untrusted_text` tag/attribute matching, capped MCP `compare_prompts` inputs, and defaulted `promptmaster-mcp --host` to `127.0.0.1` with unauthenticated `0.0.0.0` warning.
- **FastAPI, LangGraph, RAG & Supabase hardening (LangGraph `StateGraph` preserved):** Added `expose_headers=["Retry-After"]` and fixed `health_check_middleware` ordering; offloaded PDF/DOCX/tiktoken parsing to `asyncio.to_thread` with DOCX zip-bomb (25 MB) and PDF page (100) caps; short-circuited `supervisor_node` on errors via conditional edge to `END`; propagated `analyze-only` error statuses and `Retry-After`; parallelized KB + project retrieval via `asyncio.gather`; switched KB indexing to section-level chunks; gated `knowledge_vectors` RPC/embeddings on a cached non-empty check; cached singleton agents; enforced `get_optional_user` error parity for malformed/expired Bearer tokens; added JWKS refresh cooldown; fixed non-ASCII filename collisions, `delete_project` pagination, `delete_project_file` 404s, `enforce_global_prompt_cap` counts, and atomic `upsert_project_context_record`; added non-destructive `supabase/migration-v3.sql` (`TEXT` prompt history, `UNIQUE(project_id, file_name)`, `SET search_path`, HNSW guidance).
- **Frontend correctness, UX, accessibility & cleanup:** Added runtime `sanitizeHandoffPayload()` validation for `#pm=` URL hashes; added `AbortController`/request-ID guards across Optimizer/Compare/Builder; fixed Dashboard multi-file upload race, pagination, and `tokenRefreshCallback` cleanup; exposed `use_model_eval` on `/compare`; added `<form>`/`<textarea>` ergonomics on `/templates` and `/integrations`; added `scroll-mt-36 lg:scroll-mt-24`, cold-start–aware `BackendGate`, debounced offline lint pill, `aria-live` inspector feedback, and WCAG AA contrast fixes; gated HSTS/`upgrade-insecure-requests` on `!isDev` and added `COOP`; removed 7 unused `ui/*` primitives, 4 unused npm dependencies, and 3 unused starter SVGs.

## [2.0.0-staging] - 2026-12-27

Branch: `staging` (release candidate; see [docs/release-notes-staging.md](docs/release-notes-staging.md) and [docs/migration-notes.md](docs/migration-notes.md)).

### Added

- **Shared `promptmaster` Core Engine (`backend/promptmaster/`):** Framework-independent Python engine powering the FastAPI toolkit routes (`/api/v1/toolkit/*`), CLI (`promptmaster`), MCP server (`promptmaster-mcp`), and Agent Skill without requiring a database, frontend, or LLM key for deterministic workflows (`lint_prompt`, `build_prompt`, `render_prompt_template`, `search_knowledge`, deterministic rubric scoring, and structural comparison).
- **MCP Server (Official SDK v2):** Supports local `stdio` and stateless remote Streamable HTTP (`/mcp`, optional `MCP_AUTH_TOKEN` Bearer auth via `BearerAuthASGIMiddleware`), exposing:
  - **9 tools** (`lint_prompt`, `build_prompt`, `improve_prompt`, `evaluate_prompt`, `compare_prompts`, `run_prompt_tests`, `list_prompt_templates`, `render_prompt_template`, `search_knowledge`).
  - **12 resources** (9 Markdown knowledge docs including `promptmaster://knowledge/multimodal-prompting`, plus `promptmaster://rubrics`, `promptmaster://templates`, and `promptmaster://sources`).
  - **6 prompts** (`review_prompt`, `build_prompt_from_requirements`, `compare_prompt_candidates`, `evaluate_agent_system_prompt`, `design_tool_spec`, `review_context_architecture`).
- **Portable Agent Skill & Integrations:** Canonical Skill at `.agents/skills/prompt-master/` (`SKILL.md`, `references/`, `scripts/validate_prompt.py`), plus client configuration examples under `examples/mcp/` and guides under `docs/integrations/`.
- **14 Versioned Templates & Lexical Knowledge Base:** Typed variable validation and pure-Python TF-IDF search over 9 sourced Markdown reference documents (`backend/promptmaster/knowledge/sources.json`), eliminating the need for a vector database in the core toolkit.
- **Free & OpenAI-Compatible LLM Provider Presets:** Unified configuration via `LLM_*` variables and preset auto-detection for:
  - **Google AI Studio / Gemini (`gemini-3.5-flash-lite`, recommended default)** using `GEMINI_API_KEY` (requires an `AIza...` API key, **not** a Google Cloud Project ID; note the AI Studio free-tier privacy caveat — do not send confidential, regulated, or PII data on the free tier).
  - **OpenRouter** (`OPENROUTER_API_KEY`, default `deepseek/deepseek-r1:free`).
  - **Groq** (`GROQ_API_KEY`, default `openai/gpt-oss-120b` / secondary `openai/gpt-oss-20b`, replacing retired Llama 3.1/3.3 free/dev-tier models as of Aug 2026).
  - **Cerebras** (`CEREBRAS_API_KEY`, default `llama-3.3-70b`), **Mistral** (`MISTRAL_API_KEY`, default `mistral-small-latest`), **NVIDIA NIM** (`NVIDIA_API_KEY`, default `meta/llama-3.3-70b-instruct`), and zero-key local **Ollama** (`LLM_PROVIDER=ollama`, default `llama3.1`).
- **70% Slush Web Playground Pages:** Added `/builder`, `/compare`, `/templates`, and `/integrations` alongside the primary workbench at `/`, while preserving authenticated **Projects & Context File Upload** at `/dashboard`.
- **Deployment Hardening & Config Templates:** Added `frontend/.env.example`, updated `backend/.env.example`, hardened `backend/Dockerfile` (multi-stage `python:3.11-slim`, non-root `appuser`, `PORT` env support, `/health` `HEALTHCHECK`), tightened `backend/.dockerignore`, and updated `backend/render.yaml` Blueprint (with `sync: false` on secrets, Gemini default, and Groq `openai/gpt-oss-120b` fallback).

### Changed

- **70% Slush UI Redesign (`frontend/`):** Adopted the inflatable sticker-on-pastel-paper visual system across the web workbench and dashboard:
  - Surface and ink tokens: `#dceeff` (sky wash), `#ffffff` (paper white), `#cccccc` (concrete gray), `#000000` 1px outlines, `20px` / `36px` cards (`.slush-card` / `.slush-card-lg`), `1600px` pill controls (`.slush-pill` / `.slush-cta` / `.slush-ghost` / `.slush-badge`), zero gradients, and zero box-shadows.
  - Decorative elements: grainy `#4da2ff` tubular ribbon SVG (`SlushRibbon`), flush top `#000000` marquee (`MarqueeStrip`, paused on hover/focus and disabled under `prefers-reduced-motion`), and 6-color sticker palette (`#4da2ff`, `#55db9c`, `#e9ccff`, `#fb4903`, `#ffd731`, `#5c4ade`).
  - Typography: `Antonio` (display), `Inter` (UI/body), and `JetBrains_Mono` (monospace).
- **Legacy Optimizer Provider Compatibility:** `/api/v1/prompts/optimize` uses `promptmaster.providers` (OpenAI-compatible `httpx` adapter) inside the standalone LangGraph `StateGraph` (retired `langchain-openai` / `langchain-groq`).
- **Explicit OpenAI Opt-In:** `OPENAI_API_KEY` is intentionally excluded from implicit chat LLM auto-detection so an embeddings-only key never unexpectedly bills chat requests; opt in explicitly via `LLM_PROVIDER=openai`.
- **Agent & Supervisor LLM Caching:** `BaseAgent` and `Supervisor` now cache initialized LLM clients keyed by active provider config (`provider`, `base_url`, `model`, `model_name`, and a SHA-256 key fingerprint) while preserving directly injected test mocks.
- **Provider `response_format` Downgrade:** `backend/promptmaster/providers/openai_compat.py` decouples the single retry that strips `response_format` on HTTP `400` from `LLM_MAX_RETRIES`, so downgrade still works when `LLM_MAX_RETRIES=0`.
- **Documentation & Config Cleanup:** Updated `examples/mcp/codex.config.toml` from retired models to `gemini-3.5-flash-lite` (with Groq `openai/gpt-oss-120b` note) and fixed relative links in `docs/integrations/README.md`.

### Security

- **Streaming Upload Size Enforcement:** `POST /api/v1/projects/{project_id}/upload` reads uploads in **1 MB chunks** (`_read_upload_with_limit`) and fails fast with HTTP `413` when exceeding `max_upload_size_mb`.
- **Google Analytics Script Hardening:** `frontend/src/app/layout.tsx` validates `NEXT_PUBLIC_GA_ID` against `/^G-[A-Z0-9]+$/i` and interpolates it via `JSON.stringify(gaId)` to prevent script-injection XSS.
- **Clerk Server/Client Parity:** Added `isClerkServerConfigured()` (`frontend/src/lib/auth-config.ts`) requiring both a valid `pk_` publishable key and `sk_` secret key on the server (never exposing `CLERK_SECRET_KEY` to the browser) and wired it to `ClerkStatusProvider` (`frontend/src/components/clerk-status.tsx`).
- **Frontend HTTP Security Headers:** `frontend/next.config.ts` sets `poweredByHeader: false`, `productionBrowserSourceMaps: false`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and `Strict-Transport-Security`. (A strict nonce-based CSP remains to be added once exact production origins are finalized.)
- **Unauthenticated Health Probe Isolation:** Wrapped the Streamable HTTP MCP ASGI app with `HealthCheckASGIMiddleware` so `GET`/`HEAD /health` returns HTTP `200` unconditionally while `/mcp` stays protected by `BearerAuthASGIMiddleware` when `MCP_AUTH_TOKEN` is configured.

### Fixed

- **Environment Variable Loading (`.env`):** Loaded `.env` with `override=False` across the FastAPI entry point (`backend/app/main.py` + `Settings.build_toolkit_env()`) and standalone CLI/MCP entry points (`promptmaster.core.config.load_env_file`) so real process environment variables always take precedence.
- **API Client Timeouts & Safe Retries:** `ApiClient` (`frontend/src/lib/api.ts`) now enforces `AbortController` timeouts (`15000 ms` default, `60000 ms` long) and performs **`0` automatic retries on non-idempotent mutations** (`2` retries on `GET`/`HEAD` network errors only).
- **Missing-Key Error Status:** `POST /api/v1/prompts/analyze-only` now returns HTTP `503` (instead of a misleading fallback response) when no LLM provider key is configured (`error_code == "missing_api_key"`).
- **Agent Skill Validator Loading:** `.agents/skills/prompt-master/scripts/validate_prompt.py` now adds `backend/` to `sys.path` when invoked inside the repository without an editable install, reporting `mode: "promptmaster_core"` (and falling back to `standalone_fallback` only if `promptmaster` is unavailable).
- **Dead Routes & UI Reliability:** Fixed dead `/playground` links to `/#workbench`, added request-id race/unmount guards in the frontend, and resolved ESLint issues in `frontend/src/components/score-indicator.tsx`.

### Removed

- Removed legacy frontend components `frontend/src/components/optimized-prompt.tsx`, `frontend/src/components/score-card.tsx`, and duplicate `frontend/src/app/sign-up/favicon.ico`.

### Verification & Known Limitations

- **Verified locally:** `backend\venv\Scripts\pytest.exe -v backend\tests` → **90 passed, 3 warnings** (pre-existing warnings: `pytest_asyncio`, `starlette.formparsers`, `starlette.testclient`, `TestCase` collection).
- **Not yet verified externally:** Live Gemini API calls (no key configured locally), Docker image build / remote hosting / HTTPS deployment, live Clerk and Supabase credentials, and Chrome DevTools visual screenshots (`DevToolsActivePort` unavailable in the local environment).
