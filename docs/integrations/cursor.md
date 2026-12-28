# Cursor Integration

## MCP Configuration
Place [examples/mcp/cursor.mcp.json](../../examples/mcp/cursor.mcp.json) at `.cursor/mcp.json` (workspace) or `~/.cursor/mcp.json` (global), replacing `cwd` with the absolute path to `backend/`.

## Agent Skill Support
Cursor reads `.agents/skills/` and `.claude/skills/` (as well as `.cursor/skills/`), so `.agents/skills/prompt-master/SKILL.md` works directly from the repository root without duplicating files.

*Verification status: configuration example based on Cursor's documented MCP schema; not live-tested inside the Cursor desktop app.*
