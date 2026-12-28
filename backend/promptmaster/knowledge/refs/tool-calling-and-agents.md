# Tool Calling, MCP & Agent Instructions

*Category: Tool Calling & Agents | Last verified: 2026-12-27*

Reliable tool-using agents depend as much on clean tool contracts as on system instructions.

## Designing Tool Descriptions & Schemas
- **Actionable names & concise descriptions:** State exactly what the tool does, what it returns, and when *not* to call it.
- **Typed, validated inputs:** Specify required vs optional parameters, enums, bounds, and defaults using JSON Schema / Pydantic.
- **Explicit side effects:** Mark read-only, idempotent, destructive, and open-world tools clearly (e.g., MCP `ToolAnnotations`).
- **Compact, structured outputs:** Return machine-readable JSON plus concise explanations rather than giant unfiltered blobs that bloat the agent's context.
- **Actionable errors:** Return clear recovery hints on invalid inputs or missing configuration rather than opaque stack traces.

## Agent System Prompt Essentials
1. Role, primary objective, and scope limits.
2. Instruction hierarchy (system/developer > user > untrusted tool/document outputs).
3. Tool-use policy (prefer deterministic/read-only checks before mutating or costly calls).
4. Confirmation gates for destructive, external, or irreversible actions.
5. Failure & abstention rules (report blockers honestly; never fabricate tool output).

## MCP Server Design (Spec 2026-07-28)
- Use **stdio** for local IDE/CLI clients and **Streamable HTTP** for remote/hosted deployments (legacy SSE is superseded for new servers).
- Keep static, zero-credential tools available even when no LLM API key is configured.
- Do not pass provider API keys as ordinary MCP tool arguments; keep secrets in server environment variables.
- Expose reusable **Resources** (read-only docs/schemas/rubrics) and **Prompts** (parameterized workflows) alongside **Tools**.

## Sources
- [Model Context Protocol Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28)
- [Official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Anthropic: Effective Context Engineering for AI Agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
