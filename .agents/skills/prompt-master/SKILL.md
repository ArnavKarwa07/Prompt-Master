---
name: prompt-master
description: Design, audit, lint, evaluate, compare, and optimize LLM prompts, agent system instructions, tool schemas, RAG grounding prompts, and context packs. Activate when asked to write, review, debug, evaluate, or improve prompts or MCP/function-calling instructions. Do not activate for ordinary software implementation unrelated to prompting or LLM behavior.
license: MIT
compatibility: Works standalone with packaged references and scripts/validate_prompt.py (Python 3.10+). Optionally integrates with the Prompt Master MCP server when connected.
metadata:
  version: "2.0.0"
  author: "Prompt Master"
---

# Prompt Master — LLM Engineering Skill

Apply disciplined, evidence-based prompt and context engineering instead of ad-hoc rewriting.

## When NOT to Activate
- Ordinary backend/frontend coding, refactoring, or bug fixes that do not involve designing or evaluating LLM prompts, system instructions, tool specs, or RAG context assembly.
- Simple factual questions unrelated to prompt or LLM systems engineering.

## Repeatable Workflow

1. **Clarify the outcome.** Identify the task objective, target environment/model (if known), required input variables, constraints, and expected output format.
2. **Identify context needs.** Separate stable instructions from dynamic data, retrieved evidence, and untrusted inputs.
3. **Construct or inspect the prompt.**
   - *Creating a new prompt:* Use MCP `build_prompt` (if available) or structure clearly using [references/prompt-patterns.md](references/prompt-patterns.md).
   - *Reviewing an existing prompt:* Inspect directly before editing.
4. **Run deterministic validation first (zero LLM cost).**
   - With MCP: call `lint_prompt`.
   - Without MCP: run `python scripts/validate_prompt.py <file>` (or pipe prompt via stdin).
5. **Consult targeted references only as needed** (progressive disclosure):
   - Foundational principles & technique trade-offs: [references/prompt-engineering.md](references/prompt-engineering.md)
   - Context packing, attention budget, RAG grounding: [references/context-engineering.md](references/context-engineering.md)
   - Rubrics, structural vs model vs live evaluation: [references/evaluation-methodology.md](references/evaluation-methodology.md)
   - Reusable structures: [references/prompt-patterns.md](references/prompt-patterns.md)
   - MCP / function-calling tool specs & agent rules: [references/tool-calling.md](references/tool-calling.md)
   - Prompt injection, untrusted data, secrets: [references/security.md](references/security.md)
   - Concrete before/after examples: [references/examples.md](references/examples.md)
6. **Optimize conservatively when requested.** Fix concrete issues without bloating concise prompts, preserve explicit constraints and variable names, and never invent unsupported facts.
   - With MCP (and provider configured): call `improve_prompt` then re-run `lint_prompt`.
7. **Evaluate transparently.**
   - With MCP: call `evaluate_prompt` (distinguish `deterministic` structural checks from `model_judgment` scores).
   - Never claim a prompt performs better at runtime unless live test cases (`run_prompt_tests` or execution `compare_prompts`) were actually executed.
8. **Present the result.** Deliver the final prompt, key structural/rubric findings, concrete changes made, remaining assumptions, and recommended test cases.

## MCP Sequencing Guide
- **Prompt review:** `lint_prompt` → `evaluate_prompt` → `improve_prompt` → `lint_prompt`
- **Prompt creation:** gather requirements → `build_prompt` → `lint_prompt`
- **Prompt experimentation:** `compare_prompts` (with `test_cases`) → `run_prompt_tests` → summarize real outputs, latency, and failures

If the MCP server is unavailable or lacks model credentials, continue cleanly using the packaged references and `scripts/validate_prompt.py`. Never fabricate tool outputs, token usage, or test results.
