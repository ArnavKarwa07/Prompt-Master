# Prompt Patterns Reference

Choose the smallest pattern matching the task:

## 1. General Task
Objective → Context → Constraints (+ missing-info rule) → Output Format.

## 2. Code / Debug
Role + Language/Version → Task → Reference snippet/traceback → Constraints & edge cases → Brief explanation + code + test ideas.

## 3. Structured Extraction
Schema (JSON) → Optional boundary example → Delimited source text (marked data-only) → Strict JSON output + `null` for absent fields.

## 4. Classification
Closed label definitions (include `unknown`) → Tricky boundary examples (optional) → Delimited input → JSON `{label, confidence, evidence}`.

## 5. RAG Grounded Answer
Question → Delimited retrieved chunks with IDs → Cite source IDs inline → Abstain explicitly when evidence is insufficient.

## 6. Agent System Prompt
Role & Scope → Instruction Hierarchy → Tool Policy & Side Effects → Confirmation Gates → Failure/Abstention Rules → Output Style.
