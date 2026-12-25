CREATE TABLE IF NOT EXISTS spark_persona_core_sync_user_state (
    owner_id text, key text, value text NOT NULL, PRIMARY KEY(owner_id,key)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_sync_task (
    owner_id text, version text, state text, attempt_count integer, next_retry_at double precision,
    error_message text, created_at timestamptz DEFAULT current_timestamp,
    updated_at timestamptz DEFAULT current_timestamp, PRIMARY KEY(owner_id,version)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_sync_pending_user (
    owner_id text PRIMARY KEY, changed_at timestamp NOT NULL, priority integer NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS spark_persona_core_sync_source_state (
    owner_id text, source_id text, source_version bigint NOT NULL,
    synced_version bigint NOT NULL DEFAULT 0, deleted boolean NOT NULL DEFAULT false,
    PRIMARY KEY(owner_id,source_id)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_sync_audit_log (
    audit_id bigserial PRIMARY KEY, owner_id text NOT NULL, version text NOT NULL,
    watermark bigint NOT NULL, state text NOT NULL, counters text NOT NULL,
    error_message text, created_at timestamptz DEFAULT current_timestamp
);
CREATE INDEX IF NOT EXISTS spark_persona_core_sync_audit_log_owner_idx ON spark_persona_core_sync_audit_log(owner_id,audit_id);
CREATE INDEX IF NOT EXISTS spark_persona_core_sync_audit_log_owner_time_idx ON spark_persona_core_sync_audit_log(owner_id,created_at);
CREATE INDEX IF NOT EXISTS spark_persona_core_sync_audit_log_time_idx ON spark_persona_core_sync_audit_log(created_at);
CREATE INDEX IF NOT EXISTS spark_persona_core_sync_pending_user_priority_idx ON spark_persona_core_sync_pending_user(priority,changed_at);
