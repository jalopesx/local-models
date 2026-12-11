-- webapp database, version 1: conversations, audit log, backups and restores (owner: web-server).

CREATE TABLE conversations (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_name       text        NOT NULL,
    title           text        NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    last_message_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX conversations_user_last_message ON conversations (user_name, last_message_at);
CREATE INDEX conversations_last_message ON conversations (last_message_at);

CREATE TABLE messages (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id bigint      NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    role            text        NOT NULL CHECK (role IN ('user', 'assistant', 'tool')),
    content         text        NOT NULL,
    tool_name       text,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX messages_conversation ON messages (conversation_id, id);

-- Sources used by an answer: knowledge passages (kind knowledge) and web pages read (kind web).
CREATE TABLE message_sources (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    message_id  bigint NOT NULL REFERENCES messages (id) ON DELETE CASCADE,
    kind        text   NOT NULL CHECK (kind IN ('knowledge', 'web')),
    title       text   NOT NULL,
    document_id bigint,
    url         text,
    theme       text,
    page        integer,
    section     text,
    score       double precision,
    excerpt     text
);
CREATE INDEX message_sources_message ON message_sources (message_id);

-- A tool call that changes something (readOnlyHint false) waits here for the user's decision.
CREATE TABLE pending_confirmations (
    id              uuid        PRIMARY KEY,
    conversation_id bigint      NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    user_name       text        NOT NULL,
    tool_name       text        NOT NULL,
    arguments       jsonb       NOT NULL,
    state           jsonb       NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    expires_at      timestamptz NOT NULL
);
CREATE INDEX pending_confirmations_conversation ON pending_confirmations (conversation_id);

CREATE TABLE audit_log (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    "timestamp" timestamptz NOT NULL DEFAULT now(),
    user_name   text,
    profile     text,
    action      text        NOT NULL,
    target      text,
    result      text        NOT NULL,
    client_ip   text
);
CREATE INDEX audit_log_timestamp ON audit_log ("timestamp");

CREATE TABLE backups (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind          text        NOT NULL CHECK (kind IN ('manual', 'safety')),
    requested_by  text        NOT NULL,
    requested_at  timestamptz NOT NULL DEFAULT now(),
    finished_at   timestamptz,
    status        text        NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    folder        text        NOT NULL UNIQUE,
    size_bytes    bigint,
    error_message text
);

CREATE TABLE restores (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    backup_folder    text        NOT NULL,
    safety_folder    text,
    requested_by     text        NOT NULL,
    requested_at     timestamptz NOT NULL DEFAULT now(),
    finished_at      timestamptz,
    status           text        NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    error_message    text
);
