CREATE TABLE IF NOT EXISTS spark_persona_core_schema_version (
    version integer PRIMARY KEY, applied_at timestamptz DEFAULT current_timestamp
);
CREATE TABLE IF NOT EXISTS spark_persona_core_system_config (
    key varchar(255) PRIMARY KEY, value text NOT NULL, updated_at timestamptz NOT NULL
);
