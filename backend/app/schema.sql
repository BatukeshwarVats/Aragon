-- Aragon Support Intelligence — Postgres schema (with pgvector).
-- All upserts are idempotent on natural keys so re-uploading a file accumulates
-- rather than duplicates.

CREATE EXTENSION IF NOT EXISTS vector;

-- One row per uploaded source file (provenance / whole-file dedupe).
CREATE TABLE IF NOT EXISTS uploads (
    id            BIGSERIAL PRIMARY KEY,
    filename      TEXT NOT NULL,
    sha256        TEXT NOT NULL UNIQUE,
    conversations INTEGER NOT NULL DEFAULT 0,
    uploaded_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS agents (
    id    TEXT PRIMARY KEY,
    name  TEXT,
    type  TEXT
);

CREATE TABLE IF NOT EXISTS customers (
    id     TEXT PRIMARY KEY,
    name   TEXT,
    email  TEXT
);

CREATE TABLE IF NOT EXISTS conversations (
    id                TEXT PRIMARY KEY,
    upload_id         BIGINT REFERENCES uploads(id),
    created_at        BIGINT,            -- epoch seconds (as in the source export)
    updated_at        BIGINT,
    state             TEXT,
    priority          TEXT,
    title             TEXT,
    ai_title          TEXT,
    language          TEXT,
    customer_id       TEXT REFERENCES customers(id),
    time_to_admin_reply       INTEGER,
    median_time_to_reply      INTEGER,
    time_to_first_close       INTEGER,
    time_to_assignment        INTEGER,
    handling_time             INTEGER,
    count_reopens             INTEGER,
    count_assignments         INTEGER,
    count_conversation_parts  INTEGER,
    first_contact_reply_at    BIGINT,
    first_admin_reply_at      BIGINT,
    last_close_at             BIGINT,
    rating            INTEGER,
    rating_remark     TEXT,
    rated_by_agent_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_conv_created ON conversations(created_at);
CREATE INDEX IF NOT EXISTS idx_conv_state   ON conversations(state);

CREATE TABLE IF NOT EXISTS messages (
    id              TEXT PRIMARY KEY,
    conversation_id TEXT REFERENCES conversations(id),
    part_type       TEXT,
    author_type     TEXT,
    author_id       TEXT,
    author_name     TEXT,
    body            TEXT,
    created_at      BIGINT,
    seq             INTEGER
);
CREATE INDEX IF NOT EXISTS idx_msg_conv   ON messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_msg_author ON messages(author_id);

CREATE TABLE IF NOT EXISTS conversation_agents (
    conversation_id TEXT REFERENCES conversations(id),
    agent_id        TEXT REFERENCES agents(id),
    msg_count       INTEGER DEFAULT 0,
    PRIMARY KEY (conversation_id, agent_id)
);

CREATE TABLE IF NOT EXISTS conversation_enrichment (
    conversation_id     TEXT PRIMARY KEY REFERENCES conversations(id),
    transcript_hash     TEXT NOT NULL,
    sentiment           TEXT,
    inferred_csat       INTEGER,
    resolution_status   TEXT,
    solution_quality    INTEGER,
    quality_reason      TEXT,
    issue_category      TEXT,
    summary             TEXT,
    model               TEXT,
    enriched_at         TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS extracted_entities (
    id              BIGSERIAL PRIMARY KEY,
    conversation_id TEXT REFERENCES conversations(id),
    kind            TEXT,
    value           TEXT,
    quantity        DOUBLE PRECISION,
    context         TEXT
);
CREATE INDEX IF NOT EXISTS idx_entity_kind ON extracted_entities(kind);
CREATE INDEX IF NOT EXISTS idx_entity_conv ON extracted_entities(conversation_id);

-- RAG index: one embedded document per conversation, stored as a native pgvector
-- column. Cosine search uses the `<=>` operator with an IVFFlat/HNSW index.
CREATE TABLE IF NOT EXISTS conversation_vectors (
    conversation_id TEXT PRIMARY KEY REFERENCES conversations(id),
    text_hash       TEXT NOT NULL,
    document        TEXT,
    embedding       vector({{EMBED_DIM}}),
    indexed_at      TIMESTAMPTZ DEFAULT now()
);
-- HNSW index for fast approximate nearest-neighbour cosine search at scale.
CREATE INDEX IF NOT EXISTS idx_vec_embedding
    ON conversation_vectors USING hnsw (embedding vector_cosine_ops);
