CREATE TABLE IF NOT EXISTS spark_persona_core_source_revision (
    owner_id text PRIMARY KEY, revision bigint NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS spark_persona_core_source_record (
    owner_id text, id text, body text NOT NULL, ordinal bigserial,
    PRIMARY KEY(owner_id,id)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_source_change_log (
    event_no bigserial PRIMARY KEY, owner_id text NOT NULL, source_id text NOT NULL,
    source_version bigint NOT NULL, operation text NOT NULL, checksum text NOT NULL,
    created_at timestamptz DEFAULT current_timestamp, confirmed_at timestamptz,
    CONSTRAINT spark_persona_core_source_change_log_version_key UNIQUE(owner_id,source_id,source_version)
);
CREATE INDEX IF NOT EXISTS spark_persona_core_source_change_log_event_idx ON spark_persona_core_source_change_log(owner_id,event_no);
CREATE INDEX IF NOT EXISTS spark_persona_core_source_change_log_owner_time_idx ON spark_persona_core_source_change_log(owner_id,created_at);
CREATE INDEX IF NOT EXISTS spark_persona_core_source_change_log_unconfirmed_idx ON spark_persona_core_source_change_log(owner_id,created_at) WHERE confirmed_at IS NULL;
CREATE INDEX IF NOT EXISTS spark_persona_core_source_change_log_time_idx ON spark_persona_core_source_change_log(created_at);
CREATE TABLE IF NOT EXISTS spark_persona_core_source_overview (
    owner_id text PRIMARY KEY REFERENCES spark_persona_core_source_revision(owner_id) ON DELETE CASCADE,
    instance text NOT NULL, revision bigint NOT NULL, config_id text NOT NULL,
    version_day date NOT NULL, version text NOT NULL, expires_at timestamptz,
    watermark bigint NOT NULL, joined_on date, last_active timestamptz,
    display_name text, w3id text, department text, active_days text NOT NULL
);
