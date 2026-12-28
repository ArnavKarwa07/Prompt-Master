# Tool Calling & MCP Design Reference

## Tool Contract Checklist
- Clear, verb-led tool name and concise description explaining **when to call** and **when not to call**.
- Strict typed input schema (required vs optional, enums, bounds, defaults).
- Explicit side-effect annotations (`read_only_hint`, `destructive_hint`, `idempotent_hint`, `open_world_hint`).
- Compact, structured output payload that avoids bloating agent context.
- Actionable error messages with recovery hints (never raw secrets or stack traces).

## Agent Tool Policy Rules
- Prefer deterministic/read-only validation tools before model-assisted or mutating tools.
- Never pass API keys or secrets as ordinary tool arguments.
- Never fabricate tool results when a tool fails or is unavailable.
- Require explicit confirmation for destructive, external, or irreversible actions.

## Prompt Master MCP Transports (Spec 2026-07-28)
- Local clients: `stdio` transport (no remote auth needed).
- Hosted/remote clients: `streamable-http` transport at `/mcp` behind HTTPS (protect with Bearer/OAuth 2.1 verification).
