CREATE TABLE IF NOT EXISTS spark_persona_core_schedule_batch (
 tenant_id text,batch_id text,started_at double precision,total bigint DEFAULT 0,PRIMARY KEY(tenant_id,batch_id)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_schedule_queue (
 owner_id text PRIMARY KEY, tenant_id text NOT NULL, user_id text NOT NULL, dataset text NOT NULL,
 priority_level integer NOT NULL, source_kind text NOT NULL, batch_id text, group_no integer DEFAULT 0,
 first_seen_at double precision NOT NULL,last_seen_at double precision NOT NULL, due_at double precision,
 ready_at double precision NOT NULL, retry_at double precision DEFAULT 0, failure_count integer DEFAULT 0,
 state text DEFAULT 'queued', signal_key text, activity double precision DEFAULT 0
);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_queue_due_idx ON spark_persona_core_schedule_queue(tenant_id,state,priority_level,due_at,group_no,activity);
CREATE TABLE IF NOT EXISTS spark_persona_core_schedule_execution (
 id bigserial PRIMARY KEY,tenant_id text NOT NULL,owner_id text,user_id text,dataset text,
 batch_id text, lane text, priority_level integer,source_kind text,mode text,state text,
 first_seen_at double precision,due_at double precision,started_at double precision NOT NULL,
 finished_at double precision,version text,attempt_count integer,model_call_count integer DEFAULT 0,
 error_message text, details text
);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_execution_runs_idx ON spark_persona_core_schedule_execution(tenant_id,id);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_execution_user_idx ON spark_persona_core_schedule_execution(tenant_id,user_id,id);
CREATE TABLE IF NOT EXISTS spark_persona_core_schedule_model_call (
 tenant_id text, execution_id bigint, started_at double precision
);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_model_call_time_idx ON spark_persona_core_schedule_model_call(tenant_id,started_at);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_queue_init_idx ON spark_persona_core_schedule_queue(tenant_id,state,due_at,group_no,activity DESC,first_seen_at,owner_id) WHERE priority_level>=5;
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_execution_batch_idx ON spark_persona_core_schedule_execution(tenant_id,batch_id,id);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_execution_p0_idx ON spark_persona_core_schedule_execution(tenant_id,finished_at) WHERE priority_level=0 AND state='succeeded';
CREATE TABLE IF NOT EXISTS spark_persona_core_schedule_policy_revision (
 tenant_id text NOT NULL, revision bigint NOT NULL, config_text text NOT NULL,
 actor text NOT NULL, saved_at double precision NOT NULL, restored_from bigint,
 PRIMARY KEY(tenant_id,revision)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_schedule_policy_runtime (
 tenant_id text PRIMARY KEY, revision bigint NOT NULL, config_text text NOT NULL,
 checked_at double precision NOT NULL, error_message text, overrides text NOT NULL
);
CREATE TABLE IF NOT EXISTS spark_persona_core_schedule_lease (
    execution_id bigint PRIMARY KEY, tenant_id text NOT NULL,
    owner_id text NOT NULL UNIQUE, expires_at double precision NOT NULL
);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_lease_expiry_idx ON spark_persona_core_schedule_lease(tenant_id,expires_at);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_execution_uid_window_idx ON spark_persona_core_schedule_execution(tenant_id,started_at,user_id) WHERE priority_level>=0;
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_execution_timer_idx ON spark_persona_core_schedule_execution(tenant_id,started_at) WHERE user_id IS NULL;
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_execution_deadline_idx ON spark_persona_core_schedule_execution(tenant_id,due_at) WHERE state='succeeded' AND priority_level>=0 AND finished_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_execution_state_idx ON spark_persona_core_schedule_execution(tenant_id,state,id);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_queue_user_idx ON spark_persona_core_schedule_queue(tenant_id,user_id);
CREATE INDEX IF NOT EXISTS spark_persona_core_schedule_queue_deadline_idx ON spark_persona_core_schedule_queue(tenant_id,due_at);
