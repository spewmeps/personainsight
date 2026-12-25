CREATE TABLE IF NOT EXISTS spark_profile_lease (
    execution_id bigint PRIMARY KEY, tenant text NOT NULL,
    owner_id text NOT NULL UNIQUE, expires double precision NOT NULL
);
CREATE INDEX IF NOT EXISTS profile_expiry ON spark_profile_lease(tenant,expires);
