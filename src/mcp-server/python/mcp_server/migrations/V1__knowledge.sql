-- knowledge database, version 1: themes, documents, chunks and the MCP audit log.
-- The vector extension is created by the vector-db-server initialisation (template_vector).

CREATE TABLE themes (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        text        NOT NULL UNIQUE CHECK (length(trim(name)) > 0),
    description text        NOT NULL DEFAULT '',
    created_at  timestamptz NOT NULL DEFAULT now(),
    created_by  text        NOT NULL
);

CREATE TABLE documents (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    theme_id      bigint      NOT NULL REFERENCES themes (id) ON DELETE RESTRICT,
    file_name     text        NOT NULL,
    content_type  text        NOT NULL,
    size_bytes    bigint      NOT NULL,
    sha256        text        NOT NULL,
    content       bytea       NOT NULL,
    status        text        NOT NULL DEFAULT 'processing' CHECK (status IN ('processing', 'ready', 'error')),
    error_message text,
    uploaded_at   timestamptz NOT NULL DEFAULT now(),
    uploaded_by   text        NOT NULL,
    processed_at  timestamptz,
    UNIQUE (theme_id, sha256)
);
CREATE INDEX documents_theme_status ON documents (theme_id, status);

CREATE TABLE chunks (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint  NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    chunk_index integer NOT NULL,
    text        text    NOT NULL,
    page        integer,
    section     text,
    token_count integer NOT NULL,
    embedding   vector(1024) NOT NULL,
    UNIQUE (document_id, chunk_index)
);
CREATE INDEX chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);

CREATE TABLE mcp_audit_log (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    "timestamp" timestamptz NOT NULL DEFAULT now(),
    entry_point text        NOT NULL CHECK (entry_point IN ('mcp', 'admin', 'system')),
    user_name   text,
    action      text        NOT NULL,
    parameters  jsonb       NOT NULL DEFAULT '{}',
    result      text        NOT NULL,
    duration_ms integer
);
CREATE INDEX mcp_audit_log_timestamp ON mcp_audit_log ("timestamp");
