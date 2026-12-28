# Deployment Guide

Prompt Master supports three deployment modes sharing the same `promptmaster` core engine. Static tools (`lint`, `build`, `templates`, `knowledge`, structural `compare`) require zero API keys and no database.

## 1. Local stdio MCP Server (Zero Database / Zero Web Server)

```bash
cd backend
pip install -e ".[mcp]"
python -m promptmaster.mcp_server --transport stdio
```

No `MCP_AUTH_TOKEN`, Supabase, or Clerk credentials are needed for local stdio. Optional LLM credentials can be supplied if you want model-assisted tools (`improve_prompt`, `evaluate_prompt` with `use_model=true`, `run_prompt_tests`).

## 2. Remote Streamable HTTP MCP Server (Container / PaaS)

Remote Streamable HTTP **must** run behind HTTPS (TLS termination via Render, Fly.io, Railway, Cloud Run, or a reverse proxy) with `MCP_AUTH_TOKEN` set.

```bash
cd backend
pip install -e ".[mcp]"

# Generate a strong random Bearer token (never commit this value):
export MCP_AUTH_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"

# Recommended free-tier LLM default: Google Gemini API (AI Studio)
# Use an AIza... API key from https://aistudio.google.com/apikey
# (NOT a Google Cloud Project ID).
# Privacy note: Google AI Studio's free tier may use prompts to improve Google
# models; do not submit confidential, regulated, or PII data on the free tier.
export LLM_PROVIDER=gemini
export GEMINI_API_KEY="your_gemini_api_key_here"
export LLM_MODEL="gemini-3.5-flash-lite"

python -m promptmaster.mcp_server --transport streamable-http --host 0.0.0.0 --port 8001 --path /mcp
```

### Container Override (`backend/Dockerfile`)

The same non-root `backend/Dockerfile` supports both FastAPI and MCP Streamable HTTP modes:

```bash
# Build from backend/ context (docker build not yet verified in this environment)
docker build -t prompt-master-backend ./backend

# Run in Streamable HTTP MCP mode
docker run --rm -p 8001:8001 \
  -e PORT=8001 \
  -e MCP_AUTH_TOKEN="replace-with-strong-random-token" \
  -e LLM_PROVIDER=gemini \
  -e GEMINI_API_KEY="your_gemini_api_key_here" \
  -e LLM_MODEL=gemini-3.5-flash-lite \
  prompt-master-backend \
  sh -c "exec python -m promptmaster.mcp_server --transport streamable-http --host 0.0.0.0 --port \${PORT:-8080} --path /mcp"
```

> **Security (`MCP_AUTH_TOKEN` required for remote `/mcp`):** `GET /health` is mounted unconditionally on the Streamable HTTP MCP app (outside `BearerAuthASGIMiddleware`) for platform health probes, while `/mcp` **must** be protected by `MCP_AUTH_TOKEN` Bearer auth in remote deployments. Never expose an unauthenticated `/mcp` endpoint to the public internet.

> **Packaging / build-context note:** `backend/pyproject.toml` specifies `readme = "../README.md"`. Running `pip install .` or building a wheel/sdist strictly from `backend/` alone (such as inside a Docker build with `backend/` as context) will fail to locate `../README.md`. Use `requirements.txt` for isolated `backend/` builds (as `backend/Dockerfile` and `backend/render.yaml` do), or run packaging commands from the full repository layout.

### Alternative Free/OpenAI-Compatible LLM Providers

| Provider | Env Vars | Notes |
| --- | --- | --- |
| **Google Gemini (Default)** | `LLM_PROVIDER=gemini`, `GEMINI_API_KEY=AIza...`, `LLM_MODEL=gemini-3.5-flash-lite` | Recommended free default; see privacy note above. |
| **Groq (Fallback)** | `LLM_PROVIDER=groq`, `GROQ_API_KEY=...`, `LLM_MODEL=openai/gpt-oss-120b` (or `openai/gpt-oss-20b`) | Groq retired Llama 3.1/3.3 from its free/dev tier in Aug 2026. |
| **OpenRouter** | `LLM_PROVIDER=openrouter`, `OPENROUTER_API_KEY=...`, `LLM_MODEL=deepseek/deepseek-r1:free` | Aggregator with rotating free models. |
| **Cerebras / Mistral / NVIDIA** | `LLM_PROVIDER=<name>`, `<PROVIDER>_API_KEY=...`, optional `LLM_MODEL` | See `backend/.env.example` for preset base URLs and defaults. |
| **Ollama (Local / Private)** | `LLM_PROVIDER=ollama`, `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=llama3.1` | Local only; zero external API key required. |

## 3. Companion Web App (FastAPI + Next.js)

### Backend (FastAPI — Render / Fly.io / Railway / Cloud Run / Docker)

- Deploy `backend/` with `backend/Dockerfile` (non-root `appuser`, Python 3.11 slim, `PORT` env support, `/health` healthcheck) or `backend/render.yaml`.
- Start command: `sh -c "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"`
- Health probe path: `GET /health` (returns non-secret boolean configuration flags).
- Required/recommended environment variables (all secrets must be injected via host secret store, never committed):
  - `DEBUG=false`
  - `RATE_LIMIT_ENABLED=true`
  - `CORS_ORIGINS=https://your-frontend.example.com` *(exact env var read by `backend/app/core/config.py` — NOT `ALLOWED_ORIGINS`)*
  - **WARNING (`DEBUG=false` localhost CORS default):** `backend/app/core/config.py`'s built-in `cors_origins` default still includes `http://localhost:3000` and `http://127.0.0.1:3000` (plus legacy hostnames) even when `DEBUG=false`. Always override `CORS_ORIGINS` explicitly in staging and production to exact frontend origin(s) only.
  - `LLM_PROVIDER=gemini`, `GEMINI_API_KEY` (real `AIza...` key), `LLM_MODEL=gemini-3.5-flash-lite`
  - Optional Groq fallback: `GROQ_API_KEY`, `PRIMARY_MODEL=openai/gpt-oss-120b`, `SECONDARY_MODEL=openai/gpt-oss-20b` (set `LLM_PROVIDER=groq` and `LLM_MODEL=openai/gpt-oss-120b` to activate)
  - Optional Supabase (authenticated workspace features only): `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_KEY`
  - Optional Clerk Auth (protected API routes only): `CLERK_SECRET_KEY`, `CLERK_JWKS_URL`, `CLERK_ISSUER`
  - Optional embeddings (pgvector RAG; falls back to TF-IDF when unset): `EMBEDDING_PROVIDER`, `EMBEDDING_API_KEY`, `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL`
- **Reverse-proxy rate limiting note:** `uvicorn --proxy-headers` honors `X-Forwarded-For` only from trusted proxy IPs defined by `FORWARDED_ALLOW_IPS` (defaults to `127.0.0.1`). Configure `FORWARDED_ALLOW_IPS` explicitly for your platform proxy if per-client IP rate limiting is required behind a separate ingress. Do not set `*` on directly internet-reachable servers.

### Frontend (Next.js — Vercel / Node Host)

- Deploy `frontend/` using `npm ci && npm run build` and `npm run start` (or Vercel Next.js preset).
- Set environment variables (see `frontend/.env.example`):
  - `NEXT_PUBLIC_API_URL=https://your-backend.example.com/api/v1` *(must include `/api/v1`; do NOT leave as `http://localhost:8000/api/v1`)*
  - `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` (`pk_live_...` in prod, `pk_test_...` in staging)
  - `CLERK_SECRET_KEY` (`sk_live_...` in prod, `sk_test_...` in staging)
  - Optional: `NEXT_PUBLIC_GA_ID`
- `frontend/next.config.ts` disables `X-Powered-By`, disables browser source maps in production, and sets `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and `Strict-Transport-Security`. A strict nonce-based `Content-Security-Policy` should be added and verified once exact production Clerk, API, and analytics origins are finalized.

### Environment Separation

Keep separate staging and production environments with isolated:
- Frontend and backend URLs / DNS records
- Clerk applications (`pk_test_` / `sk_test_` vs `pk_live_` / `sk_live_`)
- Supabase projects and backups
- LLM provider API keys and `MCP_AUTH_TOKEN` values
- `CORS_ORIGINS` allowlists (exact origins, no wildcards)

### Non-Destructive Database Guidance

- The standalone `promptmaster` core engine, MCP server, and CLI do **not** require Supabase or PostgreSQL.
- For existing deployed Supabase databases, **never run `supabase/reset-db.sql`**. Always take a verified backup before migrations. See [database-migration-notes.md](database-migration-notes.md).

## 4. Rollback & Incident Recovery

- **Backend (Render / PaaS / Docker):** Roll back to the previous deployed image tag or commit via the hosting dashboard, and restore prior environment variables if changed. Keep previous immutable image tags rather than overwriting `:latest`.
- **Frontend (Vercel):** Promote the prior healthy deployment in the Vercel dashboard ("Instant Rollback").
- **Emergency LLM Kill-Switch:** Remove or rotate the active LLM API key (`GEMINI_API_KEY` / `GROQ_API_KEY`) and redeploy/restart; model endpoints fail closed with HTTP `503` while static toolkit endpoints and `/health` remain available.
- **Credential Exposure:** Revoke and rotate the exposed key immediately at the provider dashboard (Gemini AI Studio, Groq, Clerk, Supabase, or `MCP_AUTH_TOKEN`). Removing a secret from Git history alone does not invalidate it.
- **Database:** Restore from the latest verified pre-migration snapshot/backup if a schema migration causes issues.

## 5. Post-Deploy Smoke Checks

Run against your owned staging or production URL (replace placeholder hosts):

```bash
# Backend health probe (expect HTTP 200 and JSON status="healthy")
curl -fsS https://your-backend.example.com/health

# Confirm protected web API rejects unauthenticated access (expect 401 when Clerk configured)
curl -i https://your-backend.example.com/api/v1/projects

# Confirm remote MCP rejects missing/invalid Bearer token (expect 401 then 403)
curl -i https://your-mcp.example.com/mcp
curl -i -H "Authorization: Bearer wrong-token" https://your-mcp.example.com/mcp
curl -fsS https://your-mcp.example.com/health
```

## 6. Pre-Deployment Checklist

> Prompt Master on `staging` is **not yet verified production-ready** until every external item below is completed and verified in the target environment.

### Verified Locally in Repository
- [x] `backend/Dockerfile` uses multi-stage `python:3.11-slim`, non-root `appuser`, `PORT` env var, `exec` PID-1 forwarding, `/health` `HEALTHCHECK`, and zero baked-in secrets.
- [x] `backend/.dockerignore` excludes `.env*`, `*.pem`, `*.key`, `venv/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, tests, and `.git/`.
- [x] `backend/render.yaml` parses as valid YAML, uses `LLM_PROVIDER=gemini` / `GEMINI_API_KEY` (`sync: false`) / `LLM_MODEL=gemini-3.5-flash-lite`, documents Groq `openai/gpt-oss-120b` fallback (no Llama 3.1/3.3 defaults), sets `CORS_ORIGINS`, `DEBUG=false`, `healthCheckPath: /health`, and `sync: false` on all secrets.
- [x] `backend/pyproject.toml` parses as valid TOML, exposes `promptmaster` and `promptmaster-mcp` console scripts, and aligns `[mcp]`/`[web]` extras with `requirements.txt`.
- [x] `backend/venv` dependency resolution passes `pip check` with zero broken requirements.
- [x] `.gitignore` and `frontend/.gitignore` ignore `.env`, `.env.local`, `/.clerk/`, `venv/`, `.next/`, `*.pem`, and `*.key` while allowing `.env.example`.
- [x] `frontend/next.config.ts` sets `poweredByHeader: false`, `productionBrowserSourceMaps: false`, and baseline security headers.
- [x] `frontend/.env.example` contains placeholder variable names only (no real secrets).

### Unverified / External Prerequisites (Required Before Production Launch)
- [ ] Build and smoke-test `backend/Dockerfile` on Docker under Python 3.11 (local venv is Python 3.12.9; Docker daemon build was not executed here).
- [ ] Provision HTTPS/TLS termination, custom DNS, and certificates for frontend, backend, and (if enabled) remote MCP.
- [ ] Inject real production secrets in host secret stores: Gemini `AIza...` key (or Groq/other key), `MCP_AUTH_TOKEN`, production Clerk `pk_live_` / `sk_live_` / JWKS / issuer, and production Supabase URL/keys.
- [ ] Override `CORS_ORIGINS` on backend to exact production frontend origin(s) (exclude `localhost`).
- [ ] Set `NEXT_PUBLIC_API_URL` on frontend host to the production HTTPS `/api/v1` URL.
- [ ] Configure and browser-test a strict `Content-Security-Policy` against live Clerk, backend API, and analytics origins.
- [ ] Run full Git-history secret scan (`gitleaks git . --redact`) and rotate any flagged credential.
- [ ] Run dependency vulnerability scans (`pip-audit` on backend, `npm audit` on frontend) and generate locked pins for reproducible builds if required.
- [ ] Verify Supabase network restrictions, Row-Level Security policies, automated backups, and restore procedure (plus confirm no test/dummy data).
- [ ] Set up error tracking (e.g., Sentry), uptime monitoring on `/health`, alerting thresholds, and log retention without PII/secrets.
- [ ] Execute staging smoke tests (auth isolation between two users, 401/403, 429 rate limits, CORS, file upload limits), bounded load testing, and mobile Lighthouse audit.
- [ ] Note: `backend/app/core/config.py` default `cors_origins` still includes localhost + legacy hostnames even when `DEBUG=false` unless overridden via `CORS_ORIGINS`, and `backend/pyproject.toml` references `readme = "../README.md"` (wheel/sdist builds and `pip install .` must run from the full repo layout, not `backend/` alone).
