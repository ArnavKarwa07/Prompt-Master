# Prompt Master
### An LLM Engineering Toolkit for AI Agents

Prompt Master is an open-source **LLM Engineering Toolkit** built around one reusable, zero-web-dependency Python core engine (`promptmaster`). It helps developers and AI agents deterministically lint prompts, construct structured prompts from requirements, apply versioned templates, evaluate against transparent rubrics, compare prompt candidates, and run repeatable test suites — **not** just send text to an LLM for a rewrite.

![Core Engine](https://img.shields.io/badge/Core-Python%203.11%2B-3776AB)
![MCP](https://img.shields.io/badge/MCP-SDK%20v2%20(stdio%20%2B%20Streamable%20HTTP)-6C47FF)
![Agent Skill](https://img.shields.io/badge/Agent%20Skill-agentskills.io-009688)
![Frontend](https://img.shields.io/badge/Web%20Playground-Next.js%2016-black)

---

## Core Capabilities

**Works with zero LLM API key, zero database, and zero frontend:**
- Deterministic **prompt linting** (`lint_prompt`) — flags empty/short inputs, vague language, conflicting instructions, undefined/unused variables, duplicate lines, missing output specs/constraints/error handling, private chain-of-thought requests, and prompt-injection patterns.
- Deterministic **structured prompt construction** (`build_prompt`) — builds clean Markdown or XML prompts from typed requirements (`objective`, `role`, `task_description`, `background`, `audience`, `input_variables`, `tools`, `constraints`, `output_format`, `examples`, `success_criteria`, `failure_handling`).
- **14 versioned prompt templates** (`list_prompt_templates`, `render_prompt_template`) — strict required/optional/type validation for general, software engineering, coding/debugging, code review, data analysis, research synthesis, structured extraction, classification, summarization, tool calling, agent system prompts, RAG workflows, context engineering, and multimodal tasks.
- **Structural rubric evaluation & comparison** — 7 versioned 100-point rubrics (`general`, `coding`, `creative`, `analyst`, `agent_system`, `tool_use`, `rag`) plus custom rubric support. Clearly labeled `deterministic`.
- **Source-backed knowledge base** — 9 curated Markdown reference documents + `sources.json` index searched via lightweight pure-Python lexical TF-IDF. **No vector database required.**

**Requires a configured OpenAI-compatible LLM provider (recommended free default: Google Gemini `gemini-3.5-flash-lite` via `GEMINI_API_KEY`, or any `LLM_*` / free-tier key):**
- **Intent-preserving prompt optimization** (`improve_prompt`) — pre-lint → targeted rewrite → post-lint + unified diff + change summary.
- **Model-assisted rubric evaluation** (`evaluate_prompt` with `use_model=true`) — clearly separated from deterministic scores and tagged `model_judgment`.
- **Repeatable prompt test runs & execution comparison** (`run_prompt_tests`, `compare_prompts` with `test_cases`) — records actual outputs, measured latency, provider-reported token usage (never fabricated), assertion pass/fail, and errors.

---

## Architecture Overview

Four complementary interfaces share one core engine:

```mermaid
flowchart TB
    CORE["promptmaster Core Engine (Python)<br/>analysis · construction · optimization · evaluation<br/>experiments · templates · knowledge · providers"]

    CORE --> MCP["MCP Server (SDK v2)<br/>stdio + Streamable HTTP"]
    CORE --> CLI["CLI (promptmaster)<br/>lint · build · improve · evaluate<br/>compare · test · templates · knowledge · mcp"]
    CORE --> API["FastAPI Backend (/api/v1/toolkit/*)<br/>+ Optional Auth/Projects (Clerk + Supabase)"]
    API --> WEB["Next.js 16 Web Playground<br/>Workbench · Builder · Compare<br/>Templates · Integrations · Dashboard"]

    SKILL["Portable Agent Skill<br/>.agents/skills/prompt-master/<br/>SKILL.md + references + validate_prompt.py"] -.->|Uses when connected| MCP
    SKILL -.->|Fallback without MCP| CORE
```

### Repository Structure

```text
Prompt-Master/
├── .agents/skills/prompt-master/    # Canonical portable Agent Skill (SKILL.md, references/, scripts/)
├── backend/
│   ├── promptmaster/                # Shared framework-independent core engine
│   │   ├── analysis/                # Deterministic prompt linter
│   │   ├── construction/            # Structured prompt builder
│   │   ├── core/                    # Provider-agnostic config & text/JSON/diff utils
│   │   ├── evaluation/              # Versioned rubrics, deterministic + model-assisted scoring
│   │   ├── experiments/             # Test runner & structural/execution comparator
│   │   ├── knowledge/               # Sourced Markdown refs + sources.json + lexical search
│   │   ├── mcp_server/              # Official MCP SDK v2 server (stdio & Streamable HTTP)
│   │   ├── models/                  # Shared Pydantic v2 schemas
│   │   ├── optimization/            # Intent-preserving optimizer with before/after lint
│   │   ├── providers/               # OpenAI-compatible HTTP provider adapter & registry
│   │   ├── templates/               # 14 versioned templates + strict renderer
│   │   └── cli/                     # `promptmaster` CLI entry point
│   ├── app/                         # Companion FastAPI web API (delegates to promptmaster + optional Clerk/Supabase)
│   ├── tests/                       # Core, MCP, CLI, Agent Skill, Toolkit API, and workspace tests
│   └── pyproject.toml               # Installable package + CLI entry points
├── frontend/                        # Next.js 16 Web Playground (70% Slush flat sticker-on-pastel-paper UI)
├── docs/
│   ├── integrations/                # Codex, Claude, Cursor, VS Code/Copilot, ChatGPT guides
│   ├── deployment.md
│   └── database-migration-notes.md
├── examples/mcp/                    # Ready-to-copy MCP client configs
└── supabase/                        # Optional SQL schemas for companion web workspace
```

---

## MCP Server

Built with the **official MCP Python SDK v2 (`mcp==2.4.1`, `MCPServer`)** supporting **local `stdio`** and **remote Streamable HTTP** (`/mcp`, stateless mode, optional `MCP_AUTH_TOKEN` Bearer middleware). Legacy SSE is not used.

### Tools
| Tool | LLM Required? | Description |
| --- | :---: | --- |
| `lint_prompt` | No | Deterministic structural audit with severity-rated issues & recommendations. |
| `build_prompt` | Optional | Build structured prompt from requirements (`refine_with_llm=false` by default). |
| `improve_prompt` | Yes | Optimize prompt preserving intent; returns diff, change summary, before/after lint. |
| `evaluate_prompt` | Optional | Evaluate against named/custom rubric; separates `deterministic` vs `model_judgment`. |
| `compare_prompts` | Optional | Structural comparison without LLM; live execution when `test_cases` are supplied. |
| `run_prompt_tests` | Yes | Execute test cases and collect real outputs, latency, usage (or `null`), and errors. |
| `list_prompt_templates` | No | List all 14 versioned templates and variable schemas. |
| `render_prompt_template` | No | Validate variable types/required fields and render template + lint report. |
| `search_knowledge` | No | Lexical full-text search across sourced prompt engineering references. |

### Resources (12 total: 9 knowledge docs + 3 JSON catalogs)
- `promptmaster://knowledge/foundational-principles`
- `promptmaster://knowledge/engineering-techniques`
- `promptmaster://knowledge/context-engineering`
- `promptmaster://knowledge/tool-calling-and-agents`
- `promptmaster://knowledge/evaluation-methodology`
- `promptmaster://knowledge/security-and-reliability`
- `promptmaster://knowledge/rag-and-long-context`
- `promptmaster://knowledge/provider-and-model-guidance`
- `promptmaster://knowledge/multimodal-prompting`
- `promptmaster://rubrics` (JSON)
- `promptmaster://templates` (JSON)
- `promptmaster://sources` (JSON)

### Prompts
- `review_prompt`
- `build_prompt_from_requirements`
- `compare_prompt_candidates`
- `evaluate_agent_system_prompt`
- `design_tool_spec`
- `review_context_architecture`

---

## Agent Skill

The canonical Skill lives at [`.agents/skills/prompt-master/`](.agents/skills/prompt-master/SKILL.md) and conforms to the [Agent Skills open specification](https://agentskills.io/specification):
- Valid YAML frontmatter (`name`, `description`, `license`, `compatibility`, `metadata`).
- Progressive disclosure with concise `SKILL.md` and focused `references/*.md` files.
- Standalone `scripts/validate_prompt.py` (uses `promptmaster.analysis.linter` when importable, with a zero-dependency deterministic fallback).
- Uses MCP tools in structured sequences when available (`lint_prompt → evaluate_prompt → improve_prompt → lint_prompt`), and stays fully useful without MCP.

---

## CLI

```bash
cd backend
pip install -e ".[mcp]"

promptmaster lint path/to/prompt.txt --fail-on-issues
promptmaster build --objective "Extract invoice fields" --output-format "Strict JSON"
promptmaster evaluate path/to/prompt.txt --rubric coding --no-model
promptmaster compare --a v1.txt --b v2.txt --objective "Triage support tickets"
promptmaster test prompt.txt --cases cases.json --json
promptmaster templates --render structured_extraction --var schema='{"vendor":"string"}' --var source_text='Acme'
promptmaster knowledge --search "streamable http mcp"
promptmaster mcp --transport stdio
promptmaster mcp --transport streamable-http --port 8001 --path /mcp
```

All commands accept `--json` for automation and return meaningful exit codes (`0` success, `1` issues/failed assertions, `2` usage/configuration error).

---

## Provider Configuration

Prompt Master uses a single OpenAI-compatible HTTP adapter (`POST {LLM_BASE_URL}/chat/completions`) across the core toolkit, MCP server, CLI, and FastAPI backend — including the legacy `/api/v1/prompts/optimize` route (via `promptmaster.providers` over `httpx`, orchestrated by a standalone LangGraph `StateGraph`). Neither `langchain-openai` nor `langchain-groq` is required.

### Recommended Free Default: Google Gemini (`gemini-3.5-flash-lite`)
- Set `GEMINI_API_KEY=<your AIza... key>` from [Google AI Studio](https://aistudio.google.com/apikey) (use the API key, **not** a Google Cloud Project ID).
- Auto-detects `gemini`, model `gemini-3.5-flash-lite`, and endpoint `https://generativelanguage.googleapis.com/v1beta/openai`.
- **Privacy caveat:** Google AI Studio's free tier may use submitted prompts to improve Google models. Do not send confidential, regulated, or PII data on the free tier — use a paid/private endpoint or local **Ollama** for sensitive prompts.

### Other Free & Local Provider Presets
| Preset | Env Variable | Default Model | Notes |
| --- | --- | --- | --- |
| `gemini` *(recommended)* | `GEMINI_API_KEY` | `gemini-3.5-flash-lite` | Free tier via Google AI Studio (see privacy caveat above). |
| `openrouter` | `OPENROUTER_API_KEY` | `deepseek/deepseek-r1:free` | Free-model aggregator (`https://openrouter.ai/api/v1`). |
| `groq` | `GROQ_API_KEY` | `openai/gpt-oss-120b` | **Aug 2026 update:** Groq retired Llama 3.1/3.3 from its free/dev tier; use `openai/gpt-oss-120b` or `openai/gpt-oss-20b`. |
| `cerebras` | `CEREBRAS_API_KEY` | `llama-3.3-70b` | OpenAI-compatible free tier. |
| `mistral` | `MISTRAL_API_KEY` | `mistral-small-latest` | OpenAI-compatible free tier. |
| `nvidia` | `NVIDIA_API_KEY` | `meta/llama-3.3-70b-instruct` | OpenAI-compatible free tier. |
| `ollama` | *(none required)* | `llama3.1` | Set `LLM_PROVIDER=ollama`; fully local and private with zero API key. |

| Variable | Description |
| --- | --- |
| `LLM_PROVIDER` | `gemini`, `openrouter`, `groq`, `cerebras`, `mistral`, `nvidia`, `ollama`, `openai`, `together`, or `openai_compatible` |
| `LLM_API_KEY` | Explicit provider API key (not required for local Ollama; auto-detected from preset env vars above) |
| `LLM_BASE_URL` | Optional override URL (preset defaults provided; trailing slashes stripped) |
| `LLM_MODEL` | Target model ID (verify active IDs with your provider) |
| `LLM_TIMEOUT_SECONDS` | Request timeout (default `45`) |
| `LLM_MAX_RETRIES` | Bounded retries for transient `429`/5xx/timeouts (default `2`) |
| `EVAL_LLM_*` / `TEST_LLM_*` | Optional separate model/provider overrides for evaluation and test runs |
| `GROQ_API_KEY` | Legacy fallback automatically mapped to `groq` (`openai/gpt-oss-120b` / `openai/gpt-oss-20b`) |
| `MCP_AUTH_TOKEN` | Optional Bearer token required for remote Streamable HTTP `/mcp` calls |

- `TOGETHER_API_KEY` | `together` preset (`https://api.together.xyz/v1`) — also supported via `LLM_PROVIDER=together`.
- **Important:** No secrets are ever passed as MCP tool arguments, and `public_summary()` never exposes API keys.

---

## Integrations

See [`docs/integrations/README.md`](docs/integrations/README.md) for full instructions and verification status:
- **OpenAI Codex CLI:** [`examples/mcp/codex.config.toml`](examples/mcp/codex.config.toml) · Skill at `.agents/skills/prompt-master/`
- **Claude Code / Desktop:** [`examples/mcp/claude.mcp.json`](examples/mcp/claude.mcp.json) · Symlink Skill to `.claude/skills/prompt-master/`
- **Cursor:** [`examples/mcp/cursor.mcp.json`](examples/mcp/cursor.mcp.json) · Skill at `.agents/skills/prompt-master/`
- **VS Code / GitHub Copilot:** [`examples/mcp/vscode.mcp.json`](examples/mcp/vscode.mcp.json) · Skill at `.agents/skills/prompt-master/`
- **ChatGPT (remote HTTPS Streamable HTTP):** [`docs/integrations/chatgpt.md`](docs/integrations/chatgpt.md)

---

## Local Setup

```bash
git clone https://github.com/ArnavKarwa07/Prompt-Master.git
cd Prompt-Master
```

**Backend + MCP + CLI:**
```bash
cd backend
python -m venv venv
# Windows: .\venv\Scripts\Activate.ps1  |  macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

**Frontend (Web Playground):**
```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000` (Workbench lives at `/`, plus `/builder`, `/compare`, `/templates`, and `/integrations` — there is no `/playground` route), designed with the **70% Slush** flat sticker-on-pastel-paper UI. Auth/projects (`/dashboard`) are optional and only require Clerk + Supabase keys.

---

## Knowledge Base & No-Vector-DB Architecture

The legacy monolithic `ComprehensiveAIPromptEngineeringGuide.txt` has been removed from the repository. Active references live in `backend/promptmaster/knowledge/refs/` with citations tracked in `backend/promptmaster/knowledge/sources.json` (last verified `2026-12-27`), separating stable principles from provider-specific notes.

A vector database is **not required** for Prompt Master's core engine, MCP server, CLI, Agent Skill, or knowledge base. Pure-Python lexical TF-IDF search handles the curated Markdown corpus cleanly with zero external embedding credentials. (Optional pgvector support remains available only in the companion web app's project-file upload feature.)

---

## Testing

```bash
# Backend core, free-provider config, MCP protocol, CLI, Agent Skill, parity, and API tests (173 passing)
cd backend
pip install pytest pytest-asyncio
pytest -v

# Interactive MCP Inspector
npx @modelcontextprotocol/inspector@latest

# Frontend checks
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

---

## Deployment & Database Safety

See [`docs/deployment.md`](docs/deployment.md) and [`docs/database-migration-notes.md`](docs/database-migration-notes.md).
- Standalone MCP (`streamable-http`) and CLI require **no database**.
- **Never execute `supabase/reset-db.sql`** against a live database with user data.

---

## Known Limitations

- **Client config examples vs live client testing:** MCP SDK server protocol surface and Streamable HTTP auth are covered by automated tests; external desktop/CLI clients (Codex binary, Claude Code, Cursor, VS Code, ChatGPT hosted connector) are documented from official specs and not live-executed inside this CI environment.
- **No fabricated metrics:** Token counts and latencies are reported strictly when returned by the provider; pricing estimates are intentionally omitted.
- **Live LLM evaluation & testing require credentials:** Static tools work offline, while `improve_prompt`, model-assisted evaluation, and `run_prompt_tests` require a configured provider.
- **Remote multi-user OAuth:** `MCP_AUTH_TOKEN` protects single-tenant/private Streamable HTTP servers; public multi-user ChatGPT connectors require an external OAuth 2.1 / RFC 9728 gateway.

---

## Contributing

1. Branch from `staging`.
2. Keep core domain logic inside `backend/promptmaster/` (independent of FastAPI, Next.js, Clerk, and Supabase).
3. Update `sources.json` with verified URLs and dates whenever changing knowledge references.
4. Run `pytest -v` in `backend/` and `npm run lint && npx tsc --noEmit && npm run build` in `frontend/`.
