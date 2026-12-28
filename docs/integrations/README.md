# Prompt Master Integrations

All integrations below connect to the same shared `promptmaster` core engine via either the **MCP server** (`stdio` or `streamable-http`) or the portable **Agent Skill** (`.agents/skills/prompt-master/`).

## Compatibility & Verification Matrix

| Environment | MCP Config Example | Transport | Agent Skill Path | Status |
| --- | --- | --- | --- | --- |
| **OpenAI Codex CLI** | [codex.config.toml](../../examples/mcp/codex.config.toml) | stdio / Streamable HTTP | `.agents/skills/prompt-master/` | Configuration example (not live-tested in Codex binary) |
| **Claude Code** | [claude.mcp.json](../../examples/mcp/claude.mcp.json) | stdio / Streamable HTTP | `.claude/skills/prompt-master/` (copy/symlink from canonical) | Configuration example (not live-tested in Claude Code CLI) |
| **Cursor** | [cursor.mcp.json](../../examples/mcp/cursor.mcp.json) | stdio / Streamable HTTP | `.agents/skills/prompt-master/` or `.cursor/skills/prompt-master/` | Configuration example (not live-tested in Cursor GUI) |
| **VS Code / GitHub Copilot** | [vscode.mcp.json](../../examples/mcp/vscode.mcp.json) | stdio / Streamable HTTP | `.agents/skills/prompt-master/` or `.github/skills/prompt-master/` | Configuration example (not live-tested in VS Code) |
| **ChatGPT** | [chatgpt.md](chatgpt.md) | Remote Streamable HTTP (HTTPS + OAuth/auth) | N/A | Deployment guide only (requires hosted HTTPS endpoint) |
| **MCP Python SDK / Inspector** | `python -m promptmaster.mcp_server` | stdio & Streamable HTTP | N/A | Automated protocol tests executed in this repo |

See individual guides:
- [Codex](codex.md)
- [Claude Code / Claude Desktop](claude.md)
- [Cursor](cursor.md)
- [VS Code / GitHub Copilot](vscode-copilot.md)
- [ChatGPT Remote MCP](chatgpt.md)

## Maintaining One Canonical Agent Skill
Always edit the canonical Skill at `.agents/skills/prompt-master/`. For clients that look in another directory, create a symlink (never maintain forked copies):

**Linux / macOS:**
```bash
mkdir -p .claude/skills
ln -s ../../.agents/skills/prompt-master .claude/skills/prompt-master
```

**Windows (PowerShell, Developer Mode or Admin):**
```powershell
New-Item -ItemType Directory -Force -Path .claude\skills | Out-Null
New-Item -ItemType SymbolicLink -Path .claude\skills\prompt-master -Target (Resolve-Path .agents\skills\prompt-master)
```
