# Migration Notes (`staging` / v2.0.0-staging)

Follow these steps when upgrading an existing Prompt Master deployment or local checkout to `staging` (`v2.0.0-staging`).

> **Zero-database standalone option:** The new `promptmaster` core engine, CLI, MCP server, and Agent Skill require **no Supabase database and no LLM API key** for deterministic workflows (`lint`, `build`, `templates`, `knowledge`, structural `compare`). The database and Clerk sections below apply only to the optional companion web workspace (`/dashboard`).

---

## 1. Migrate Off Retired Groq Llama 3.1 / 3.3 Models

Groq retired **Llama 3.1 / 3.3** from its free/developer tier in **August 2026**. Choose one of the active presets below (only **one** provider is required):

### Option A — Recommended Free Default: Google Gemini (`gemini-3.5-flash-lite`)

1. Create an API key (format: `AIza...`) in Google AI Studio: <https://aistudio.google.com/apikey>.
   - **Important:** Paste your **`AIza...` API key** into `GEMINI_API_KEY` — **do not** enter a Google Cloud Project ID.
2. **Privacy caveat:** Google AI Studio's free tier may use submitted prompts to improve Google models. Do **not** submit confidential, regulated, or PII data on the free tier. Use a paid/private endpoint or local Ollama (Option D) for sensitive prompts.
3. Configure backend environment variables:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key_here
LLM_MODEL=gemini-3.5-flash-lite
```

### Option B — Stay on Groq (`openai/gpt-oss-120b` / `openai/gpt-oss-20b`)

Update any references to retired Llama 3.1/3.3 models in your `.env`, host secrets, or MCP configs:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=your_groq_api_key_here
LLM_MODEL=openai/gpt-oss-120b
PRIMARY_MODEL=openai/gpt-oss-120b
SECONDARY_MODEL=openai/gpt-oss-20b
```

### Option C — Other Free / OpenAI-Compatible Providers

| Preset | `LLM_PROVIDER` | API Key Variable | Default `LLM_MODEL` |
| --- | --- | --- | --- |
| OpenRouter | `openrouter` | `OPENROUTER_API_KEY` | `deepseek/deepseek-r1:free` |
| Cerebras | `cerebras` | `CEREBRAS_API_KEY` | `llama-3.3-70b` |
| Mistral | `mistral` | `MISTRAL_API_KEY` | `mistral-small-latest` |
| NVIDIA NIM | `nvidia` | `NVIDIA_API_KEY` | `meta/llama-3.3-70b-instruct` |

### Option D — Zero-Key Local & Private: Ollama

```env
LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.1
```

### Important: `OPENAI_API_KEY` Is Not Auto-Promoted

Setting `OPENAI_API_KEY` alone (for project-file embeddings) no longer implicitly activates OpenAI for chat optimization or toolkit calls. If you intentionally want OpenAI as your chat LLM, set `LLM_PROVIDER=openai` explicitly.

---

## 2. Environment Variable Changes

Reference templates: [`../backend/.env.example`](../backend/.env.example) and [`../frontend/.env.example`](../frontend/.env.example).

### Backend

| Variable | Change / Action | Notes |
| --- | --- | --- |
| `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | **New (unified)** | Shared across `/api/v1/toolkit/*`, legacy `/api/v1/prompts/optimize`, CLI, and MCP server. |
| `GEMINI_API_KEY` | **New (recommended default)** | Must be an `AIza...` AI Studio key, not a GCP Project ID. |
| `OPENROUTER_API_KEY`, `CEREBRAS_API_KEY`, `MISTRAL_API_KEY`, `NVIDIA_API_KEY` | **New (optional presets)** | Auto-detected when `LLM_PROVIDER` is unset. |
| `EVAL_LLM_*` / `TEST_LLM_*` | **New (optional overrides)** | Separate model/provider settings for evaluation and test runs. |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES` | **New (defaults `45`, `2`)** | `response_format` downgrade on HTTP `400` retries once even if `LLM_MAX_RETRIES=0`. |
| `PRIMARY_MODEL`, `SECONDARY_MODEL` | **Updated defaults** | Now default to `openai/gpt-oss-120b` and `openai/gpt-oss-20b` (Groq fallback). |
| `MCP_AUTH_TOKEN`, `MCP_HOST`, `MCP_PORT`, `MCP_PATH` | **New (remote MCP)** | `MCP_AUTH_TOKEN` is required to protect remote Streamable HTTP `/mcp`. `GET`/`HEAD /health` remains unauthenticated for platform probes. |
| `CORS_ORIGINS` | **Verify explicitly** | `backend/app/core/config.py` defaults still include localhost origins and legacy hostnames even when `DEBUG=false`. Always override with exact frontend origin(s) in staging/production. |

> **`.env` precedence:** FastAPI (`backend/app/main.py`) and standalone CLI/MCP (`load_env_file`) load `.env` with `override=False`, so real process environment variables always take precedence over `.env` values.

### Frontend

| Variable | Change / Action | Notes |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | **Verify path** | Must include `/api/v1` (e.g., `http://localhost:8000/api/v1` locally, or your HTTPS backend `/api/v1` URL in staging/production). |
| `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` | **Both Clerk keys required** | Must start with `pk_` (`pk_test_...` for local/staging, `pk_live_...` for production). |
| `CLERK_SECRET_KEY` | **Both Clerk keys required** | Server-only (`sk_test_...` / `sk_live_...`). Never expose to the browser bundle. |
| `NEXT_PUBLIC_GA_ID` | **Optional (validated)** | Disabled when unset. Must match `^G-[A-Z0-9]+$` (case-insensitive) to be emitted; serialized with `JSON.stringify`. |

---

## 3. Clerk Auth Parity (`pk_` + `sk_` Both Required)

`isClerkServerConfigured()` (`frontend/src/lib/auth-config.ts`) checks **both** `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` (`pk_...`) and `CLERK_SECRET_KEY` (`sk_...`) on the server and rejects placeholder values. The result is passed to the client through `ClerkStatusProvider` (`frontend/src/components/clerk-status.tsx`).

- **If either key is missing or still a placeholder:** Clerk stays disabled cleanly on both server and client so public toolkit routes (`/`, `/builder`, `/compare`, `/templates`, `/integrations`) still render without crashing.
- **To enable Sign In / Sign Up / `/dashboard`:** Configure **both** matching keys from the same Clerk environment (`pk_test_` + `sk_test_` or `pk_live_` + `sk_live_`), plus backend `CLERK_SECRET_KEY`, `CLERK_JWKS_URL`, and optionally `CLERK_ISSUER`.

---

## 4. Non-Destructive Supabase Migration (Companion Web App Only)

> **CAUTION — NEVER run `supabase/reset-db.sql` against a live database with user data.** Always take a full backup snapshot before executing any schema change.

If you run the authenticated companion web app (`/dashboard`) against an existing Supabase v1 database, apply the **non-destructive** migration script [`../supabase/migration-v2.sql`](../supabase/migration-v2.sql) via the Supabase SQL Editor (also see [database-migration-notes.md](database-migration-notes.md)):

What `supabase/migration-v2.sql` does:
1. Adds nullable `user_id UUID REFERENCES users(id) ON DELETE CASCADE` to `prompt_history` and drops `NOT NULL` from `project_id` so prompt history can exist without a project.
2. Backfills `prompt_history.user_id` from `projects.user_id` where `NULL`, and adds `idx_prompt_history_user_id`.
3. Creates `user_context_vectors` (with indexes, RLS policies, and the `match_user_context_vectors` similarity-search function) for optional project-file pgvector RAG.
4. Creates `user_analytics` (with index and RLS policies).
5. Replaces v2 `prompt_history` RLS policies for direct user-owned rows (`user_id = auth.uid()`).

Also ensure a private Supabase Storage bucket named `user-files` (`Public: false`) exists if you use project context uploads (the backend enforces a streaming 1 MB chunk reader returning HTTP `413` above `max_upload_size_mb`).

---

## 5. Route, MCP & Packaging Updates

- **Route update:** `/playground` no longer exists; update bookmarks and links to `/#workbench`.
- **Codex MCP config:** Re-copy [`../examples/mcp/codex.config.toml`](../examples/mcp/codex.config.toml) if your local config still specifies a retired Groq model.
- **Agent Skill script:** `.agents/skills/prompt-master/scripts/validate_prompt.py` now loads `promptmaster_core` from `backend/` automatically when executed inside the repo (no manual `PYTHONPATH` required).
- **Docker / Render build context:** `backend/pyproject.toml` references `readme = "../README.md"`, which lies outside `rootDir: backend`. Keep isolated backend builds installing from `requirements.txt` (matching `backend/Dockerfile` and `backend/render.yaml`).

---

## 6. Post-Upgrade Verification

### Verified Locally in Repository
```powershell
# Run backend test suite (verified on staging: 90 passed, 3 pre-existing warnings)
backend\venv\Scripts\pytest.exe -v backend\tests
```

### Additional Checks to Run After Configuring Your External Environment
These were **not** run in the local environment (missing live Gemini/Clerk/Supabase keys, Docker daemon, and DevTools):
1. Verify `GET /health` returns HTTP `200` on your backend (and MCP Streamable HTTP server if enabled, plus `401`/`403` on unauthenticated `/mcp`).
2. Run a live prompt optimization and `POST /api/v1/prompts/analyze-only` call after setting a valid `GEMINI_API_KEY` (or Groq `openai/gpt-oss-120b` key). Confirm `503` when the key is intentionally unset.
3. Build `backend/Dockerfile` in Docker under Python 3.11 and smoke-test `/health`.
4. Verify `/sign-in`, `/sign-up`, `/dashboard` project creation, and a file upload over the configured size limit returning HTTP `413` against live Clerk and Supabase staging credentials.
5. Inspect the 70% Slush UI visually in a real browser across desktop and mobile viewports.

See [release-notes-staging.md](release-notes-staging.md) and [deployment.md](deployment.md) for rollback steps and production prerequisites.
