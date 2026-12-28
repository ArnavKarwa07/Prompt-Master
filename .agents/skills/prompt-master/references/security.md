# Security & Reliability Reference

## Threats to Check in Every Prompt or Agent
1. **Direct & indirect prompt injection:** Instructions hidden inside user input, uploaded files, web pages, or retrieved chunks.
2. **Instruction-boundary breakouts:** Closing tags like `</context>` appearing inside untrusted input. Neutralize them in code before interpolation.
3. **Secret & credential leakage:** API keys, bearer tokens, or service-role keys placed inside prompts, logs, or MCP arguments.
4. **Over-broad tool authority:** Giving an LLM unrestricted shell, filesystem, or database tools when scoped operations suffice.
5. **Unvalidated outputs:** Passing LLM JSON/SQL/HTML straight into downstream systems without schema validation.

## Remember
Prompt wording improves robustness, **not** authorization. Always enforce auth, user/project isolation, rate limits, size limits, and timeouts in deterministic server code outside the model.
