# Database Migration Notes (Non-Destructive)

The new `promptmaster` core engine, MCP server, CLI, and Agent Skill **do not require Supabase or a vector database**.

For the companion web application:
- Existing `users`, `projects`, and `prompt_history` tables remain supported.
- **Never execute `supabase/reset-db.sql` against a live database with user data.**
- Always take a full backup before applying schema changes.

## Embedding Dimension Considerations (Gemini `gemini-embedding-001` vs OpenAI)
If you enable pgvector-backed project context embeddings in the companion web app, your `user_context_vectors.embedding` column and `match_user_context_vectors` function must match the active embedding model's output dimension:
- **OpenAI (`text-embedding-3-small`, schema default in `supabase/migration-v2.sql`):** `vector(1536)` (`EMBEDDING_DIMENSION=1536`).
- **Google Gemini free embeddings (`gemini-embedding-001`):** supports Matryoshka (`dimensions`) scaling on the OpenAI-compatible endpoint, so it can match the existing `vector(1536)` column directly (`EMBEDDING_DIMENSION=1536`), or use `768` only if you intentionally migrate/re-index the column and RPC signature (after taking a full backup).
- When no embedding provider is configured (or if an embedding call fails), project context retrieval falls back cleanly to lexical TF-IDF with no vector column changes required.

## Optional Cleanup of Obsolete Vector Infrastructure
If you no longer use pgvector-backed project context embeddings in the web app, take a backup first, obtain explicit approval, and run this manual SQL **only if you intend to retire vector storage**:

```sql
-- MANUAL & DESTRUCTIVE: Back up your database before running.
-- Uncomment only after explicit approval.
-- DROP FUNCTION IF EXISTS match_knowledge_vectors;
-- DROP FUNCTION IF EXISTS match_user_context_vectors;
-- DROP TABLE IF EXISTS knowledge_vectors;
-- DROP TABLE IF EXISTS user_context_vectors;
```
