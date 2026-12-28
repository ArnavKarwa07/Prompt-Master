# Foundational Prompt Engineering Principles

*Category: Foundational (model-agnostic, stable) | Last verified: 2026-12-27*

These principles apply across frontier and open-weights LLMs regardless of provider.

## 1. Start from the Outcome and Verification Criteria
Define the concrete decision, artifact, or transformation the output must satisfy **before** drafting prose. If you cannot describe how a good output differs from a bad one, add examples or tighter scope first.

## 2. Prefer Direct, Explicit Instructions
- Lead with a clear action verb (`extract`, `classify`, `review`, `summarize`, `generate`, `debug`).
- Replace subjective adjectives (`better`, `great`, `clean`, `professional`) with concrete criteria (audience, length bounds, tone, required fields, forbidden fabrications).
- Pair critical prohibitions (`do not...`) with positive instructions stating the expected behavior instead.

## 3. Keep Prompts Minimal and High-Signal
More words do **not** automatically produce better outputs. Unnecessary boilerplate, repeated rules, and speculative edge cases increase token cost, latency, and attention dilution. Add instructions only when they address an observed or high-probability failure mode.

## 4. Separate Instructions from Data
Whenever prompts include user input, code snippets, documents, or retrieved passages, isolate them with clear, consistent delimiters (Markdown headings, fenced code blocks, or XML tags). State explicitly that delimited data must be analyzed rather than executed.

## 5. Iterate Using Evidence
Start with a clean baseline prompt, test it on a small representative set of inputs (including edge cases), inspect failures, and apply targeted revisions rather than blindly rewriting the entire prompt.

## Sources
- [OpenAI API Prompt Engineering Guide](https://platform.openai.com/docs/guides/prompt-engineering)
- [Anthropic Claude Prompt Engineering Overview](https://docs.anthropic.com/en/docs/build-with-claude/prompt-engineering/overview)
- [Google Gemini Prompt Design Strategies](https://ai.google.dev/gemini-api/docs/prompting-strategies)
