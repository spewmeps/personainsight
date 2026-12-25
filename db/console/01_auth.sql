CREATE TABLE IF NOT EXISTS spark_persona_console_auth_account (
    id uuid PRIMARY KEY, name varchar(255) NOT NULL, email varchar(255) NOT NULL,
    password_hash text NOT NULL, role varchar(20) NOT NULL,
    created_at timestamptz NOT NULL, last_login_at timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS spark_persona_console_auth_account_email_idx ON spark_persona_console_auth_account(email);
CREATE UNIQUE INDEX IF NOT EXISTS spark_persona_console_auth_account_single_role_idx ON spark_persona_console_auth_account(role) WHERE role='admin';
CREATE TABLE IF NOT EXISTS spark_persona_console_auth_refresh_token (
    jti uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES spark_persona_console_auth_account(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL, used_at timestamptz, created_at timestamptz NOT NULL
);
