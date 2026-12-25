CREATE TABLE IF NOT EXISTS spark_site_revision (
    owner_id text PRIMARY KEY, revision bigint NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS spark_site_docs (
    owner_id text, id text, body text NOT NULL, ordinal bigserial,
    PRIMARY KEY(owner_id,id)
);
CREATE TABLE IF NOT EXISTS spark_site_settings (
    owner_id text, key text, value text NOT NULL, PRIMARY KEY(owner_id,key)
);
CREATE TABLE IF NOT EXISTS spark_site_jobs (
    owner_id text, version text, state text, attempt integer, next_retry double precision,
    error text, created_at timestamptz DEFAULT current_timestamp,
    updated_at timestamptz DEFAULT current_timestamp, PRIMARY KEY(owner_id,version)
);
CREATE TABLE IF NOT EXISTS spark_site_pending (
    owner_id text PRIMARY KEY, changed_at timestamp NOT NULL, priority integer NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS spark_memory_history (
    id text PRIMARY KEY, memory_id text, old_memory text, new_memory text,
    event text, created_at text, updated_at text, is_deleted integer,
    actor_id text, role text, ordinal bigserial
);
CREATE INDEX IF NOT EXISTS history_by_memory ON spark_memory_history(memory_id);
CREATE TABLE IF NOT EXISTS spark_memory_messages (
    id text PRIMARY KEY, session_scope text, role text, content text, name text,
    created_at text, ordinal bigserial
);
CREATE INDEX IF NOT EXISTS messages_by_session ON spark_memory_messages(session_scope, ordinal);

CREATE TABLE IF NOT EXISTS spark_site_change_log (
    event_no bigserial PRIMARY KEY, owner_id text NOT NULL, source_id text NOT NULL,
    source_version bigint NOT NULL, operation text NOT NULL, checksum text NOT NULL,
    created_at timestamptz DEFAULT current_timestamp, confirmed_at timestamptz,
    UNIQUE(owner_id,source_id,source_version)
);
CREATE INDEX IF NOT EXISTS change_by_owner ON spark_site_change_log(owner_id,event_no);
CREATE TABLE IF NOT EXISTS spark_memory_sync_state (
    owner_id text, source_id text, source_version bigint NOT NULL,
    synced_version bigint NOT NULL DEFAULT 0, deleted boolean NOT NULL DEFAULT false,
    PRIMARY KEY(owner_id,source_id)
);
CREATE TABLE IF NOT EXISTS spark_memory_source_ref (
    owner_id text, source_id text, memory_id text, knowledge_level text NOT NULL,
    PRIMARY KEY(owner_id,source_id,memory_id)
);
CREATE INDEX IF NOT EXISTS ref_by_memory ON spark_memory_source_ref(owner_id,memory_id);
CREATE TABLE IF NOT EXISTS spark_memory_delete_task (
    owner_id text, subject text NOT NULL, memory_id text,
    created_at timestamptz DEFAULT current_timestamp, completed_at timestamptz,
    PRIMARY KEY(owner_id,memory_id)
);
CREATE TABLE IF NOT EXISTS spark_memory_sync_audit (
    audit_id bigserial PRIMARY KEY, owner_id text NOT NULL, version text NOT NULL,
    watermark bigint NOT NULL, state text NOT NULL, counters text NOT NULL,
    error text, created_at timestamptz DEFAULT current_timestamp
);
CREATE INDEX IF NOT EXISTS audit_by_owner ON spark_memory_sync_audit(owner_id,audit_id);

-- Join by the request UUID. The upstream ORM maps request logs to spark_admin_request_logs.
CREATE TABLE IF NOT EXISTS spark_site_request_context (
    request_id uuid PRIMARY KEY, trace_id text NOT NULL, subject text,
    business_user_id text, dataset text, request_type text NOT NULL,
    task_id text, created_at timestamptz DEFAULT current_timestamp
);
CREATE INDEX IF NOT EXISTS site_request_by_user ON spark_site_request_context(subject,created_at);
CREATE INDEX IF NOT EXISTS site_request_by_task ON spark_site_request_context(task_id);
CREATE INDEX IF NOT EXISTS changes_by_time ON spark_site_change_log(owner_id,created_at);
CREATE INDEX IF NOT EXISTS audit_by_time ON spark_memory_sync_audit(owner_id,created_at);

CREATE TABLE IF NOT EXISTS spark_site_request_payload (
    request_id uuid PRIMARY KEY REFERENCES spark_site_request_context(request_id) ON DELETE CASCADE,
    tenant text NOT NULL, request_input text NOT NULL, response_output text NOT NULL
);
