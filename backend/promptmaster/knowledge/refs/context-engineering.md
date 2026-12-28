# Context Engineering Architecture

*Category: Context Engineering | Last verified: 2026-12-27*

Prompt engineering optimizes *how* instructions are phrased; **context engineering** manages *what information* enters the model's attention window at each step.

## Core Principles
1. **Treat context as a finite attention budget.** Even large context windows experience signal dilution, higher latency, and higher cost when stuffed with irrelevant text.
2. **Minimize, don't dump.** Curate the smallest set of high-signal facts, schemas, examples, and tool definitions needed for the current turn.
3. **Progressive disclosure.** Keep always-on instructions compact (e.g., Skill YAML frontmatter or concise system prompt), and load detailed references or files only when needed.
4. **Separate stable instructions from volatile state.** Keep durable policies, personas, and rules separate from dynamic user inputs, working memory, and retrieved snippets (which also improves prompt caching on supported providers).
5. **Avoid universal token-ratio assumptions.** Token counts vary by tokenizer, language, code density, and punctuation. Measure token counts with the target tokenizer or report estimates transparently as estimates.

## Recommended Context Pack Layout
1. Persistent instructions & instruction hierarchy.
2. Current working state (decisions made, open constraints, brief summary).
3. Minimal curated reference facts with source IDs.
4. Current user request.
5. Output contract & fallback/abstention rule.

## Sources
- [Anthropic: Effective Context Engineering for AI Agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [Agent Skills Open Specification](https://agentskills.io/specification)
