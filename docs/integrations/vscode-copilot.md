# VS Code / GitHub Copilot Integration

## MCP Configuration
Place [examples/mcp/vscode.mcp.json](../../examples/mcp/vscode.mcp.json) at `.vscode/mcp.json`. Note VS Code uses the top-level `"servers"` key (not `"mcpServers"`) and `${env:VAR}` syntax for environment variables.

## Agent Skill Discovery
GitHub Copilot / VS Code scans `.agents/skills/` and `.github/skills/`, so `.agents/skills/prompt-master/SKILL.md` is ready to discover from the repository root.

*Verification status: configuration example based on VS Code's documented `.vscode/mcp.json` schema; not live-tested inside VS Code UI.*
