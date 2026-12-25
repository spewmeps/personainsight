CREATE TABLE IF NOT EXISTS spark_persona_core_auth_api_key (
    id uuid PRIMARY KEY, key_prefix varchar(12) NOT NULL, key_hash text NOT NULL,
    label varchar(255) NOT NULL,
    created_by uuid NOT NULL REFERENCES spark_persona_console_auth_account(id) ON DELETE CASCADE,
    last_used_at timestamptz, revoked_at timestamptz, created_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS spark_persona_core_auth_api_key_prefix_idx ON spark_persona_core_auth_api_key(key_prefix);
