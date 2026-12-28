-- =====================================================
-- Prompt Master - Complete Database Reset Script (V2)
-- Recreates all tables, pgvector indexes, RPC functions,
-- triggers, and RLS policies from scratch.
-- WARNING: Destroys all existing data!
-- =====================================================

DROP TABLE IF EXISTS user_context_vectors CASCADE;
DROP TABLE IF EXISTS user_analytics CASCADE;
DROP TABLE IF EXISTS project_context CASCADE;
DROP TABLE IF EXISTS prompt_history CASCADE;
DROP TABLE IF EXISTS projects CASCADE;
DROP TABLE IF EXISTS users CASCADE;
DROP TABLE IF EXISTS knowledge_vectors CASCADE;

DROP FUNCTION IF EXISTS match_user_context_vectors CASCADE;
DROP FUNCTION IF EXISTS match_knowledge_vectors CASCADE;
DROP FUNCTION IF EXISTS get_db_size_mb CASCADE;
DROP FUNCTION IF EXISTS cleanup_old_prompt_history CASCADE;
DROP FUNCTION IF EXISTS update_updated_at CASCADE;

-- Required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";

-- Users (Clerk user ID mapped deterministically via UUID v5)
CREATE TABLE users (
    id UUID PRIMARY KEY,
    email VARCHAR(255),
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_users_email ON users(email);

-- Projects
CREATE TABLE projects (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_projects_user_id ON projects(user_id);

-- Prompt history (V2: direct user_id, optional project_id)
CREATE TABLE prompt_history (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    project_id UUID REFERENCES projects(id) ON DELETE CASCADE,
    prompt_text VARCHAR(1000) NOT NULL,
    optimized_prompt VARCHAR(2000),
    agent_used VARCHAR(50) NOT NULL,
    score INTEGER CHECK (score >= 0 AND score <= 100),
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_prompt_history_user_id ON prompt_history(user_id);
CREATE INDEX idx_prompt_history_project_id ON prompt_history(project_id);
CREATE INDEX idx_prompt_history_created_at ON prompt_history(created_at DESC);

-- Shared prompt engineering knowledge base vectors
CREATE TABLE knowledge_vectors (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    embedding vector(1536),
    chunk_summary VARCHAR(255) NOT NULL,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_knowledge_vectors_embedding
    ON knowledge_vectors
    USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

-- Project context file metadata (raw files live in private Supabase Storage)
CREATE TABLE project_context (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    storage_path VARCHAR(500) NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_type VARCHAR(50),
    file_size_bytes INTEGER,
    processed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_project_context_project_id ON project_context(project_id);

-- Per-user/project context embeddings for RAG
CREATE TABLE user_context_vectors (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    project_id UUID REFERENCES projects(id) ON DELETE CASCADE,
    embedding vector(1536),
    content_text TEXT,
    file_name VARCHAR(255),
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_user_context_vectors_user_id ON user_context_vectors(user_id);
CREATE INDEX idx_user_context_vectors_project_id ON user_context_vectors(project_id);
CREATE INDEX idx_user_context_vectors_embedding
    ON user_context_vectors
    USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

-- User analytics (reserved for aggregated metrics)
CREATE TABLE user_analytics (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    total_prompts INTEGER DEFAULT 0,
    total_score_sum INTEGER DEFAULT 0,
    agent_usage JSONB DEFAULT '{}',
    last_activity TIMESTAMPTZ DEFAULT NOW(),
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_user_analytics_user_id ON user_analytics(user_id);

-- Similarity search: shared knowledge base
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

-- Similarity search: user/project context vectors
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

-- Utility functions
CREATE OR REPLACE FUNCTION get_db_size_mb()
RETURNS NUMERIC
LANGUAGE sql
AS $$
    SELECT pg_database_size(current_database()) / (1024 * 1024)::NUMERIC;
$$;

CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_projects_updated_at
    BEFORE UPDATE ON projects
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at();

-- Enable RLS on all tables
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE prompt_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE project_context ENABLE ROW LEVEL SECURITY;
ALTER TABLE knowledge_vectors ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_context_vectors ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_analytics ENABLE ROW LEVEL SECURITY;

-- Service role full access policies (used by FastAPI backend)
CREATE POLICY "Service role full access on users" ON users FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "Service role full access on projects" ON projects FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "Service role full access on prompt_history" ON prompt_history FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "Service role full access on project_context" ON project_context FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "Service role full access on knowledge_vectors" ON knowledge_vectors FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "Service role full access on user_context_vectors" ON user_context_vectors FOR ALL USING (auth.role() = 'service_role');
CREATE POLICY "Service role full access on user_analytics" ON user_analytics FOR ALL USING (auth.role() = 'service_role');

-- User-facing RLS policies (defense in depth for direct client access)
CREATE POLICY "Users can view own profile" ON users FOR SELECT USING (auth.uid() = id);
CREATE POLICY "Users can update own profile" ON users FOR UPDATE USING (auth.uid() = id);
CREATE POLICY "Users can view own projects" ON projects FOR SELECT USING (user_id = auth.uid());
CREATE POLICY "Users can create own projects" ON projects FOR INSERT WITH CHECK (user_id = auth.uid());
CREATE POLICY "Users can update own projects" ON projects FOR UPDATE USING (user_id = auth.uid());
CREATE POLICY "Users can delete own projects" ON projects FOR DELETE USING (user_id = auth.uid());
CREATE POLICY "Users can view own prompt history" ON prompt_history FOR SELECT USING (user_id = auth.uid());
CREATE POLICY "Users can create own prompt history" ON prompt_history FOR INSERT WITH CHECK (user_id = auth.uid());
CREATE POLICY "Users can manage own project context" ON project_context FOR ALL USING (
    project_id IN (SELECT id FROM projects WHERE user_id = auth.uid())
) WITH CHECK (
    project_id IN (SELECT id FROM projects WHERE user_id = auth.uid())
);
CREATE POLICY "Users can manage own context vectors" ON user_context_vectors FOR ALL USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
CREATE POLICY "Users can view own analytics" ON user_analytics FOR SELECT USING (user_id = auth.uid());
CREATE POLICY "Authenticated users can read knowledge" ON knowledge_vectors FOR SELECT USING (auth.role() = 'authenticated');
