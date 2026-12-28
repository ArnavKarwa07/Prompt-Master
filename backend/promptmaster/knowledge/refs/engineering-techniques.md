# Prompt Engineering Techniques & Trade-offs

*Category: Techniques (context-dependent) | Last verified: 2026-12-27*

No single technique works best for every task. Treat each pattern below as a trade-off to validate with tests.

## Zero-Shot vs Few-Shot Prompting
- **Zero-shot** is fast, token-efficient, and often sufficient for well-understood tasks on capable modern models.
- **Few-shot** helps when label boundaries, formatting rules, or tone are easier to show than describe.
- *Correction to outdated advice:* Few-shot is **not** universally better than zero-shot. Poor or overly narrow examples can anchor the model to superficial patterns, waste tokens, or degrade performance on reasoning models that prefer concise task statements.

## Delimiters: Markdown vs XML vs Fences
- Consistent structure matters more than any single syntax.
- *Correction to outdated advice:* XML is **not** inherently superior to Markdown across all models. Anthropic documents strong responsiveness to XML tags for Claude, while Markdown headings and JSON/fenced blocks work equally cleanly across OpenAI, Google, and open-weights models. Pick one consistent convention per prompt.

## Reasoning & Explanations
- *Correction to outdated advice:* Do **not** universally append "think step by step" to every prompt. Modern reasoning models already allocate internal reasoning compute; forcing redundant prose steps can increase latency and cost without accuracy gains.
- Do **not** ask models to expose private/hidden chain-of-thought. Instead, request concise justifications, quoted evidence, intermediate artifacts, or verifiable checks (`checks_passed`, citations, unit tests).

## Structured Outputs & Constrained Generation
- When downstream code consumes the response, prefer native structured output / JSON Schema enforcement from the provider API rather than relying solely on prompt instructions.
- Always validate outputs in application code (e.g., Pydantic) and handle parse failures explicitly.

## Task Decomposition & Chaining
- Split complex multi-stage tasks (extract → verify → transform → summarize) into focused steps when a single prompt repeatedly drops constraints or mixes conflicting roles.
- Keep decomposition proportional: extra round-trips add latency and failure points.

## Sources
- [OpenAI API Prompt Engineering Guide](https://platform.openai.com/docs/guides/prompt-engineering)
- [Anthropic Claude Prompt Engineering Overview](https://docs.anthropic.com/en/docs/build-with-claude/prompt-engineering/overview)
- [Google Gemini Prompt Design Strategies](https://ai.google.dev/gemini-api/docs/prompting-strategies)
