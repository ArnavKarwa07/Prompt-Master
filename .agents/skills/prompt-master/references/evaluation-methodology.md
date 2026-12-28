# Evaluation Methodology Reference

Always distinguish **three levels of evidence**:

| Level | What It Measures | LLM Required? | Trust Boundary |
| --- | --- | :---: | --- |
| **Deterministic lint / structural** | Prompt syntax, variables, contradictions, delimiters, injection markers | No | Repeatable facts about the prompt text only |
| **Model-assisted rubric** | Semantic clarity, specificity, rubric alignment with quoted evidence | Yes | Probabilistic judgment — not ground truth |
| **Live execution tests** | Actual model outputs on fixed input cases + assertions, latency, real token usage | Yes | Only method that proves runtime output quality |

## Experiment Hygiene
- Compare candidates using the **same** objective, rubric version, test cases, model, and temperature.
- Never fabricate token usage, costs, or benchmark improvements.
- Report missing provider usage fields as unavailable (`null`).
- State clearly when a comparison is structural-only vs execution-backed.
