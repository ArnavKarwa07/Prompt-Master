# OpenAI Codex Integration

## Local stdio MCP Setup
Copy [examples/mcp/codex.config.toml](../../examples/mcp/codex.config.toml) into `~/.codex/config.toml` or `.codex/config.toml` and replace the `cwd` path with your local checkout's `backend/` directory.

```toml
[mcp_servers.prompt_master]
command = "python"
args = ["-m", "promptmaster.mcp_server", "--transport", "stdio"]
cwd = "/ABSOLUTE/PATH/TO/Prompt-Master/backend"
```

## Remote Streamable HTTP Setup
```toml
[mcp_servers.prompt_master_remote]
url = "https://your-mcp-host.example.com/mcp"
bearer_token_env_var = "PROMPT_MASTER_MCP_TOKEN"
```

## Agent Skill
Codex discovers `.agents/skills/prompt-master/SKILL.md` directly from the repository root.

*Verification status: configuration matches documented Codex TOML format; automated verification was run against the MCP Python SDK server directly rather than the external Codex CLI binary.*
