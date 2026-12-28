# Provider & Model-Specific Guidance

*Category: Provider-Specific (changes more frequently — verify before upgrading) | Last verified: 2026-12-27*

Keep temporary provider details isolated here so stable principles stay clean.

## OpenAI
- **Docs:** https://platform.openai.com/docs/guides/prompt-engineering
- **Notes:** Use developer/system instructions for hierarchy and rules, native JSON Schema / Structured Outputs when available, and concise objective-driven prompts for reasoning models (avoid forcing redundant step-by-step prose).

## Anthropic (Claude)
- **Docs:** https://docs.anthropic.com/en/docs/build-with-claude/prompt-engineering/overview
- **Notes:** Responds reliably to explicit, direct phrasing and structured XML tags (`<instructions>`, `<context>`, `<example>`) to separate sections. Pair negative rules with concrete positive guidance.

## Google (Gemini)
- **Docs:** https://ai.google.dev/gemini-api/docs/prompting-strategies
- **Notes:** Structure prompts around Persona/Context, Task verb, Reference data, and Format. Supports long multimodal inputs; still curate relevant sections to preserve focus and minimize latency.

## OpenAI-Compatible Providers (Groq, OpenRouter, Together, Ollama, vLLM)
- Prompt Master's provider adapter speaks standard `POST {LLM_BASE_URL}/chat/completions`.
- Some open-weights endpoints reject `response_format: {"type": "json_object"}` on specific models; Prompt Master gracefully retries once without `response_format` and extracts validated JSON safely.
- Always confirm current active model IDs in your provider's documentation rather than relying on hardcoded defaults.

## Protocol & Packaging Standards
- **MCP Specification (`2026-07-28`):** https://modelcontextprotocol.io/specification/2026-07-28 — stdio (local) and Streamable HTTP (remote); `MCPServer` in Python SDK v2.
- **Agent Skills Specification:** https://agentskills.io/specification — `SKILL.md` with strict YAML frontmatter (`name`, `description`, optional `license`, `compatibility`, `metadata`, `allowed-tools`).

## Maintenance Process
1. Re-verify URLs and guidance quarterly or when upgrading major model families.
2. Update `sources.json` `last_verified` only after checking the actual official page.
3. Never commit unverified claims, invented benchmarks, or undocumented model names.
