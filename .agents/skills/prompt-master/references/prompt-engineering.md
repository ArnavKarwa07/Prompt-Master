# Prompt Engineering Reference

Stable, model-agnostic principles and context-dependent technique trade-offs.

## Core Checklist
1. **Outcome first:** Define the exact decision, artifact, or transformation needed.
2. **Direct verb:** Start tasks with concrete verbs (`extract`, `review`, `classify`, `summarize`, `debug`).
3. **Positive framing:** Pair critical prohibitions with explicit desired behavior.
4. **Proportional length:** Add instructions only to address real ambiguity or observed failure modes.
5. **Clear boundaries:** Separate instructions from data with consistent delimiters (Markdown or XML).
6. **Edge cases:** Define what to do when input is missing, ambiguous, or invalid.

## Context-Dependent Corrections
- **Few-shot vs zero-shot:** Few-shot helps subtle format/label boundaries; zero-shot often suffices on straightforward tasks and avoids over-anchoring.
- **XML vs Markdown:** Pick one consistent delimiter style. Claude responds strongly to XML tags; Markdown headings/fences work broadly across providers.
- **Reasoning guidance:** Do not force "think step by step" unconditionally on modern reasoning models, and never ask to expose private chain-of-thought. Request concise explanations, evidence quotes, or verifiable artifacts.
- **Structured outputs:** Prefer native JSON Schema / structured outputs from the provider API and validate outputs in code.
