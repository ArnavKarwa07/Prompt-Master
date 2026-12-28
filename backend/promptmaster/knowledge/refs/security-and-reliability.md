# Prompt Security & Reliability

*Category: Security | Last verified: 2026-12-27*

Prompt design is only one layer of defense—never rely on a prompt alone to enforce authorization or data boundaries.

## Key Risks (OWASP LLM Top 10)
- **Prompt injection (direct & indirect):** Untrusted text inside user inputs, uploaded files, web pages, or retrieved chunks attempts to override instructions or trigger unauthorized tool calls.
- **Sensitive information disclosure:** Exposing system prompts, API keys, service-role tokens, or cross-user records.
- **Improper output handling:** Passing unvalidated model output directly into SQL, shell commands, HTML/DOM, or file paths.

## Practical Mitigations
1. **Delimiter + framing:** Wrap untrusted data in clear tags/fences, neutralize matching closing tags in application code, and state that embedded instructions must be ignored.
2. **Enforce auth outside the model:** Validate JWTs, user/project ownership, rate limits, and input size caps in deterministic server code *before* building prompts.
3. **Secrets stay server-side:** Never pass LLM API keys, database keys, or bearer tokens through prompts or MCP tool arguments.
4. **Least-privilege tools:** Keep read-only tools read-only; do not expose arbitrary shell, filesystem, or database tools via MCP unless strictly sandboxed and required.
5. **Remote MCP authorization:** Protect hosted Streamable HTTP servers with proper bearer/OAuth 2.1 verification (see MCP Authorization spec & RFC 9728) when exposing user-specific or costly capabilities.
6. **Bounded retries, timeouts & safe errors:** Set explicit HTTP timeouts, bounded retries for transient `429`/5xx errors, and never return raw stack traces or credentials to clients.

## Sources
- [OWASP Top 10 for LLM Applications](https://genai.owasp.org/llm-top-10/)
- [Model Context Protocol Specification (2026-07-28)](https://modelcontextprotocol.io/specification/2026-07-28)
