# LLM Evaluation, Rubrics & Experimentation

*Category: Evaluation | Last verified: 2026-12-27*

A prompt optimization claim is only as trustworthy as the evaluation behind it.

## Separate Evaluation Types Explicitly
1. **Deterministic structural checks:** Repeatable rules run on the prompt text itself (empty check, undefined variables, contradictions, delimiters, injection markers, duplicate lines). Cost: zero LLM calls. Limitation: cannot prove runtime output quality.
2. **Model-assisted rubric judgment:** An LLM evaluates the prompt (or output) against weighted criteria with quoted evidence. Useful for semantic nuance, but **probabilistic**—never treat an LLM-generated number as objective ground truth.
3. **Execution tests (golden datasets):** Running prompt candidates against fixed input cases on a target model with explicit assertions (JSON validity, required/forbidden terms, exact schema, domain checks). This is the **only** mode that measures actual runtime output behavior.

## Good Experiment Hygiene
- Hold the **objective**, **rubric version**, **test cases**, **model**, and **temperature** constant when comparing candidates.
- Record real latency and provider-reported token usage. Leave missing metrics as `null` rather than fabricating estimates or outdated pricing.
- Track regression cases for bugs you previously fixed so future edits don't silently break them.
- Clearly document assumptions and sample size limitations.

## Sources
- [OpenAI API Prompt Engineering Guide](https://platform.openai.com/docs/guides/prompt-engineering)
- [Google Gemini Prompt Design Strategies](https://ai.google.dev/gemini-api/docs/prompting-strategies)
