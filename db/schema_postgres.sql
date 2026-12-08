-- PROSPECT Production Schema: PostgreSQL + pgvector + Full-Text Search
-- Mirrors the SQLite demo repository (src/prospect/db.py) while enabling
-- hybrid BM25-style full-text + BGE-small (384-d) vector search in Supabase.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS users (
    id          TEXT PRIMARY KEY,
    email       TEXT UNIQUE NOT NULL,
    name        TEXT NOT NULL DEFAULT '',
    role        TEXT NOT NULL DEFAULT 'student',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS institutions (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    country     TEXT NOT NULL DEFAULT '',
    homepage    TEXT,
    works_count INTEGER NOT NULL DEFAULT 0,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS professors (
    id              TEXT PRIMARY KEY,
    openalex_id     TEXT UNIQUE NOT NULL,
    name            TEXT NOT NULL,
    institution_id  TEXT NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    institution     TEXT NOT NULL,
    country         TEXT NOT NULL DEFAULT '',
    orcid           TEXT,
    homepage        TEXT,
    works_count     INTEGER NOT NULL DEFAULT 0,
    cited_by_count  INTEGER NOT NULL DEFAULT 0,
    h_index         INTEGER NOT NULL DEFAULT 0,
    last_pub_year   INTEGER NOT NULL DEFAULT 0,
    topics          JSONB NOT NULL DEFAULT '[]'::jsonb,
    search_doc      TSVECTOR,
    embedding       VECTOR(384),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_professors_institution ON professors(institution_id);
CREATE INDEX IF NOT EXISTS idx_professors_search_doc ON professors USING GIN (search_doc);
CREATE INDEX IF NOT EXISTS idx_professors_embedding ON professors USING ivfflat (embedding vector_cosine_ops) WITH (lists = 50);

CREATE TABLE IF NOT EXISTS papers (
    id              TEXT PRIMARY KEY,
    professor_id    TEXT NOT NULL REFERENCES professors(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    abstract        TEXT NOT NULL DEFAULT '',
    year            INTEGER,
    doi             TEXT,
    venue           TEXT,
    cited_by_count  INTEGER NOT NULL DEFAULT 0,
    topics          JSONB NOT NULL DEFAULT '[]'::jsonb,
    embedding       VECTOR(384)
);

CREATE INDEX IF NOT EXISTS idx_papers_professor ON papers(professor_id);

CREATE TABLE IF NOT EXISTS profiles (
    id          TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    filename    TEXT NOT NULL,
    cv_text     TEXT NOT NULL,
    data        JSONB NOT NULL,
    confirmed   BOOLEAN NOT NULL DEFAULT FALSE,
    meta        JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS targets (
    id          TEXT PRIMARY KEY,
    profile_id  TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    data        JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS shortlists (
    id            TEXT PRIMARY KEY,
    profile_id    TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    professor_id  TEXT NOT NULL,
    rank          INTEGER NOT NULL,
    score         DOUBLE PRECISION NOT NULL,
    fit           DOUBLE PRECISION NOT NULL,
    recency       DOUBLE PRECISION NOT NULL,
    activity      DOUBLE PRECISION NOT NULL,
    professor     JSONB NOT NULL,
    method        TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_shortlists_profile ON shortlists(profile_id);

CREATE TABLE IF NOT EXISTS explanations (
    id            TEXT PRIMARY KEY,
    shortlist_id  TEXT NOT NULL REFERENCES shortlists(id) ON DELETE CASCADE,
    text          TEXT NOT NULL,
    citations     JSONB NOT NULL DEFAULT '[]'::jsonb,
    verified      BOOLEAN NOT NULL DEFAULT FALSE,
    unsupported   JSONB NOT NULL DEFAULT '[]'::jsonb,
    latency_ms    DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    cost_usd      DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS drafts (
    id            TEXT PRIMARY KEY,
    shortlist_id  TEXT NOT NULL REFERENCES shortlists(id) ON DELETE CASCADE,
    subject       TEXT NOT NULL,
    body          TEXT NOT NULL,
    claims        JSONB NOT NULL DEFAULT '[]'::jsonb,
    unsupported   INTEGER NOT NULL DEFAULT 0,
    verified      BOOLEAN NOT NULL DEFAULT FALSE,
    mode          TEXT NOT NULL DEFAULT 'rag_verified',
    word_count    INTEGER NOT NULL DEFAULT 0,
    gmail_id      TEXT,
    gmail_mode    TEXT,
    thread_id     TEXT,
    reply_status  TEXT NOT NULL DEFAULT 'draft',
    latency_ms    DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    cost_usd      DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_drafts_shortlist ON drafts(shortlist_id);

CREATE TABLE IF NOT EXISTS events (
    id          TEXT PRIMARY KEY,
    draft_id    TEXT REFERENCES drafts(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,
    detail      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
