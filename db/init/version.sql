CREATE TABLE IF NOT EXISTS spark_persona_migrations (
    version integer PRIMARY KEY, applied_at timestamptz DEFAULT current_timestamp
);
