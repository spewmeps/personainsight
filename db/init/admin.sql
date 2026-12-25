-- 后台管理。字段与上游 Mem0 ORM 保持一致，主键和时间由应用写入。
CREATE TABLE IF NOT EXISTS spark_admin_users (
    id uuid PRIMARY KEY, name varchar(255) NOT NULL, email varchar(255) NOT NULL,
    password_hash text NOT NULL, role varchar(20) NOT NULL,
    created_at timestamptz NOT NULL, last_login_at timestamptz
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_users_email ON spark_admin_users(email);
CREATE UNIQUE INDEX IF NOT EXISTS only_admin ON spark_admin_users(role) WHERE role='admin';

CREATE TABLE IF NOT EXISTS spark_admin_api_keys (
    id uuid PRIMARY KEY, key_prefix varchar(12) NOT NULL, key_hash text NOT NULL,
    label varchar(255) NOT NULL,
    created_by uuid NOT NULL REFERENCES spark_admin_users(id) ON DELETE CASCADE,
    last_used_at timestamptz, revoked_at timestamptz, created_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS spark_admin_refresh_token_jtis (
    jti varchar(255) PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES spark_admin_users(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL, used_at timestamptz, created_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS spark_admin_request_logs (
    id uuid PRIMARY KEY, method varchar(16) NOT NULL, path varchar(512) NOT NULL,
    status_code integer NOT NULL, latency_ms double precision NOT NULL,
    auth_type varchar(32) NOT NULL, created_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS spark_admin_settings (
    key varchar(255) PRIMARY KEY, value text NOT NULL, updated_at timestamptz NOT NULL
);
