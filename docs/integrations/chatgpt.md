# ChatGPT Remote MCP Integration

ChatGPT connects only to **publicly reachable HTTPS** remote MCP servers using **Streamable HTTP** (usually ending in `/mcp`). Local `localhost` endpoints require a tunnel during development.

## Requirements
1. Deploy the Prompt Master MCP server over HTTPS using:
   ```bash
   python -m promptmaster.mcp_server --transport streamable-http --host 0.0.0.0 --port 8001 --path /mcp
   ```
2. Verify the endpoint responds properly using the MCP Inspector:
   ```bash
   npx @modelcontextprotocol/inspector@latest
   ```
3. **Authentication & Security:**
   - For anonymous, read-only public static tools (no user data, no paid LLM key exposed), unauthenticated read-only connectors are permitted in some workspaces.
   - For any deployment exposing configured LLM API keys or user data, protect the endpoint with proper authorization. Prompt Master includes optional `MCP_AUTH_TOKEN` Bearer verification via `BearerAuthASGIMiddleware`; for full multi-user ChatGPT OAuth 2.1 connectors, place an OAuth 2.1 / RFC 9728-compliant gateway (e.g., Auth0, Cloudflare Access, or Clerk OAuth proxy) in front of the `/mcp` endpoint.
4. **Workspace limitations:** Custom remote MCP connector availability depends on your OpenAI account/workspace tier and administrator policies.

*Verification status: deployment guide only — requires a publicly hosted HTTPS URL and an eligible ChatGPT workspace.*
