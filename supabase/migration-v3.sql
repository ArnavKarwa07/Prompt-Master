-- =====================================================
-- Prompt Master - Migration V3 (Non-Destructive Hardening)
-- 1. Widens prompt_history text columns to TEXT
-- 2. Adds UNIQUE (project_id, file_name) on project_context
-- 3. Hardens SQL functions with SET search_path = public, pg_temp
-- 4. Aligns default match_threshold to 0.3 (matching backend config)
-- 5. Hardens RLS UPDATE policy and removes duplicate legacy v1 policies
-- 6. Includes optional HNSW index guidance for small/Nano-tier tables
-- =====================================================

-- 1. Widen prompt_history columns from VARCHAR(1000)/(2000) to TEXT
--    (non-destructive; preserves all existing rows)
ALTER TABLE prompt_history
    ALTER COLUMN prompt_text TYPE TEXT,
    ALTER COLUMN optimized_prompt TYPE TEXT;

-- 2. Deduplicate any existing (project_id, file_name) rows in project_context
--    keeping the most recently created row, then add UNIQUE constraint.
--    (Pre-check query:
--     SELECT project_id, file_name, COUNT(*) FROM project_context
--     GROUP BY project_id, file_name HAVING COUNT(*) > 1;)
DELETE FROM project_context pc
USING (
    SELECT id, ROW_NUMBER() OVER (
        PARTITION BY project_id, file_name
        ORDER BY created_at DESC, id DESC
    ) AS rn
    FROM project_context
) ranked
WHERE pc.id = ranked.id AND ranked.rn > 1;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'uq_project_context_project_file'
          AND conrelid = 'project_context'::regclass
    ) THEN
        ALTER TABLE project_context
            ADD CONSTRAINT uq_project_context_project_file
            UNIQUE (project_id, file_name);
    END IF;
END;
$$;

-- 3. Harden SQL functions with explicit search_path and align match_threshold = 0.3
CREATE OR REPLACE FUNCTION match_knowledge_vectors(
    query_embedding vector(1536),
    match_threshold FLOAT DEFAULT 0.3,
    match_count INT DEFAULT 5
)
RETURNS TABLE (
    id UUID,
    chunk_summary VARCHAR(255),
    metadata JSONB,
    similarity FLOAT
)
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
BEGIN
    RETURN QUERY
    SELECT
        kv.id,
        kv.chunk_summary,
        kv.metadata,
        1 - (kv.embedding <=> query_embedding) AS similarity
    FROM knowledge_vectors kv
    WHERE 1 - (kv.embedding <=> query_embedding) > match_threshold
    ORDER BY kv.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

CREATE OR REPLACE FUNCTION match_user_context_vectors(
    query_embedding vector(1536),
    p_user_id UUID,
    p_project_id UUID DEFAULT NULL,
    match_threshold FLOAT DEFAULT 0.3,
    match_count INT DEFAULT 5
)
RETURNS TABLE (
    id UUID,
    content_text TEXT,
    file_name VARCHAR(255),
    metadata JSONB,
    similarity FLOAT
)
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
BEGIN
    RETURN QUERY
    SELECT
        ucv.id,
        ucv.content_text,
        ucv.file_name,
        ucv.metadata,
        1 - (ucv.embedding <=> query_embedding) AS similarity
    FROM user_context_vectors ucv
    WHERE ucv.user_id = p_user_id
      AND (p_project_id IS NULL OR ucv.project_id = p_project_id)
      AND 1 - (ucv.embedding <=> query_embedding) > match_threshold
    ORDER BY ucv.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

CREATE OR REPLACE FUNCTION get_db_size_mb()
RETURNS NUMERIC
LANGUAGE sql
SET search_path = public, pg_temp
AS $$
    SELECT pg_database_size(current_database()) / (1024 * 1024)::NUMERIC;
$$;

CREATE OR REPLACE FUNCTION cleanup_old_prompt_history()
RETURNS INTEGER
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
DECLARE
    deleted_count INTEGER;
BEGIN
    WITH ranked_history AS (
        SELECT id, ROW_NUMBER() OVER (
            PARTITION BY project_id
            ORDER BY created_at DESC
        ) AS rn
        FROM prompt_history
        WHERE project_id IS NOT NULL
    )
    DELETE FROM prompt_history
    WHERE id IN (
        SELECT id FROM ranked_history WHERE rn > 50
    );

    GET DIAGNOSTICS deleted_count = ROW_COUNT;
    RETURN deleted_count;
END;
$$;

CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public, pg_temp
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- 4. Harden RLS UPDATE policy on users with WITH CHECK
DROP POLICY IF EXISTS "Users can update own profile" ON users;
CREATE POLICY "Users can update own profile" ON users
    FOR UPDATE
    USING (auth.uid() = id)
    WITH CHECK (auth.uid() = id);

-- 5. Remove duplicate legacy v1 prompt_history policies superseded by v2 policies
DROP POLICY IF EXISTS "Users can view own prompt history" ON prompt_history;
DROP POLICY IF EXISTS "Users can create prompt history" ON prompt_history;

-- Ensure v2 policies exist cleanly (supports both project-scoped and standalone rows)
DROP POLICY IF EXISTS "Users can view own prompt history v2" ON prompt_history;
CREATE POLICY "Users can view own prompt history v2" ON prompt_history
    FOR SELECT USING (user_id = auth.uid());

DROP POLICY IF EXISTS "Users can create prompt history v2" ON prompt_history;
CREATE POLICY "Users can create prompt history v2" ON prompt_history
    FOR INSERT WITH CHECK (user_id = auth.uid());

-- =====================================================
-- 6. OPTIONAL: HNSW Index Upgrade Guidance (Small / Nano-Tier Tables)
-- =====================================================
-- IVFFlat with lists = 100 performs poorly on small tables (< ~10,000 rows)
-- and requires sufficient rows before training to avoid low recall.
-- If your pgvector version supports HNSW (pgvector >= 0.5.0), consider
-- running these statements during a low-traffic window:
--
-- DROP INDEX IF EXISTS idx_knowledge_vectors_embedding;
-- CREATE INDEX idx_knowledge_vectors_embedding
--     ON knowledge_vectors
--     USING hnsw (embedding vector_cosine_ops);
--
-- DROP INDEX IF EXISTS idx_user_context_vectors_embedding;
-- CREATE INDEX idx_user_context_vectors_embedding
--     ON user_context_vectors
--     USING hnsw (embedding vector_cosine_ops);
