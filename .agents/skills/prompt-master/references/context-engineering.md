# Context Engineering Reference

Prompt engineering optimizes instructions; context engineering curates the *information* inside the model's attention budget.

## Key Practices
- **Minimize noise:** Supply only the facts, schemas, files, and examples required for the current step.
- **Progressive disclosure:** Keep always-on instructions short; load references, templates, and docs on demand.
- **Separate static vs volatile content:** Put durable rules first and dynamic user inputs/working state after.
- **Token budgeting:** Measure tokens with the target tokenizer or label estimates transparently as estimates; do not assume fixed word-to-token ratios across languages or code.
- **RAG grounding:** Label retrieved passages with stable IDs, require inline citations, and instruct explicit abstention when evidence is missing or conflicting.
- **When lexical search suffices:** Prefer structured Markdown/JSON + lexical/TF-IDF search for small curated corpora before introducing a vector database.
