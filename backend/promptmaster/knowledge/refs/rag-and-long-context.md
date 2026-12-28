# RAG Design & Long-Context Management

*Category: Context Engineering | Last verified: 2026-12-27*

Choose the simplest retrieval mechanism that actually solves your recall problem.

## When Lexical Search Beats a Vector Database
For small, curated, well-structured corpora (such as a compact prompt engineering reference library of Markdown and JSON files), **direct indexing + TF-IDF/BM25 lexical search** is fast, deterministic, zero-cost, requires no embedding API keys, and has zero infrastructure overhead.

Consider adding embeddings / a vector database **only** when:
- The corpus is large enough that manual/lexical indexing misses paraphrases frequently, AND
- You have an eval set proving embedding retrieval measurably improves recall over lexical search.

## Grounding & Citation Prompt Patterns
- Assign stable source IDs (`[doc-1]`, `[file.md#chunk-2]`) to every retrieved passage.
- Require the model to ground factual claims in the supplied passages and cite source IDs inline.
- Include an **explicit abstention rule**: if retrieved passages lack the answer or conflict, say so plainly rather than blending speculation into cited facts.
- Always enforce a token budget so oversized retrieval batches cannot crowd out system instructions or the user's question.

## Sources
- [Anthropic: Effective Context Engineering for AI Agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- [OpenAI API Prompt Engineering Guide](https://platform.openai.com/docs/guides/prompt-engineering)
