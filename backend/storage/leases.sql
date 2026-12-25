CREATE TABLE IF NOT EXISTS profile_lease (
    execution_id bigint PRIMARY KEY, tenant text NOT NULL,
    owner_id text NOT NULL UNIQUE, expires double precision NOT NULL
);
CREATE INDEX IF NOT EXISTS profile_expiry ON profile_lease(tenant,expires);
