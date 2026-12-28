# Claude Code & Claude Desktop Integration

## Project-Level MCP Setup (`.mcp.json`)
Copy [examples/mcp/claude.mcp.json](../../examples/mcp/claude.mcp.json) to your project root as `.mcp.json`, or register via CLI:

```bash
claude mcp add --transport stdio prompt-master -- python -m promptmaster.mcp_server --transport stdio
```

For remote Streamable HTTP:
```bash
claude mcp add --transport http prompt-master https://your-mcp-host.example.com/mcp
```

## Agent Skill Installation
Claude Code scans `.claude/skills/`. Symlink (or copy during packaging) from `.agents/skills/prompt-master/` so one canonical Skill is maintained:
```bash
mkdir -p .claude/skills
ln -s ../../.agents/skills/prompt-master .claude/skills/prompt-master
```

*Verification status: configuration example based on official Claude Code `.mcp.json` format; not live-tested inside Claude Code / Desktop binaries.*
