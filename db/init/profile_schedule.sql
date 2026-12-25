CREATE TABLE IF NOT EXISTS spark_profile_activity (
 owner_id text PRIMARY KEY, accessed double precision NOT NULL, consumed double precision DEFAULT 0 NOT NULL
);
CREATE TABLE IF NOT EXISTS spark_profile_batch (
 tenant text,batch text,started double precision,total bigint DEFAULT 0,PRIMARY KEY(tenant,batch)
);
CREATE TABLE IF NOT EXISTS spark_profile_queue (
 owner_id text PRIMARY KEY, tenant text NOT NULL, uid text NOT NULL, dataset text NOT NULL,
 level_no integer NOT NULL, source_kind text NOT NULL, batch text, group_no integer DEFAULT 0,
 first_seen double precision NOT NULL,last_seen double precision NOT NULL, due double precision,
 ready double precision NOT NULL, retry_at double precision DEFAULT 0, failures integer DEFAULT 0,
 state text DEFAULT 'queued', signal_key text, activity double precision DEFAULT 0
);
CREATE INDEX IF NOT EXISTS profile_due ON spark_profile_queue(tenant,state,level_no,due,group_no,activity);
CREATE TABLE IF NOT EXISTS spark_profile_execution (
 id bigserial PRIMARY KEY,tenant text NOT NULL,owner_id text,uid text,dataset text,
 batch text, lane text, level_no integer,source_kind text,mode text,state text,
 first_seen double precision,due double precision,started double precision NOT NULL,
 finished double precision,version text,attempt integer,calls integer DEFAULT 0,
 error text, details text
);
CREATE INDEX IF NOT EXISTS profile_runs ON spark_profile_execution(tenant,id);
CREATE INDEX IF NOT EXISTS profile_user_runs ON spark_profile_execution(tenant,uid,id);
CREATE TABLE IF NOT EXISTS spark_profile_call (
 tenant text, execution_id bigint, started double precision
);
CREATE INDEX IF NOT EXISTS profile_call_time ON spark_profile_call(tenant,started);
CREATE INDEX IF NOT EXISTS profile_dirty_agent ON spark_profile_activity(accessed) WHERE accessed>consumed;
CREATE INDEX IF NOT EXISTS profile_init_order ON spark_profile_queue(tenant,state,due,group_no,activity DESC,first_seen,owner_id) WHERE level_no>=5;
CREATE INDEX IF NOT EXISTS profile_batch_runs ON spark_profile_execution(tenant,batch,id);
CREATE INDEX IF NOT EXISTS profile_p0_service ON spark_profile_execution(tenant,finished) WHERE level_no=0 AND state='succeeded';

-- Append-only per-tenant revisions. Revision 0 captures the file before first publish.
CREATE TABLE IF NOT EXISTS spark_profile_policy_revision (
 tenant text NOT NULL, revision bigint NOT NULL, config_text text NOT NULL,
 actor text NOT NULL, saved_at double precision NOT NULL, restored_from bigint,
 PRIMARY KEY(tenant,revision)
);
CREATE TABLE IF NOT EXISTS spark_profile_policy_runtime (
 tenant text PRIMARY KEY, revision bigint NOT NULL, config_text text NOT NULL,
 checked_at double precision NOT NULL, error text, overrides text NOT NULL
);
