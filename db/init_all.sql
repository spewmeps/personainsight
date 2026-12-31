-- PersonaInsight 首次安装合集，使用 openGauss 管理账号整份执行。
-- 预先创建数据库及 mem0app、spark 角色。应用模式 mem0app 必须为空。
-- 默认 text-embedding-v4，1024 维。两张外部来源表已存在时原样保留。
-- 由 python3 scripts/database/build_init_sql.py 生成，请修改模块文件后重新生成。
BEGIN;
SELECT pg_advisory_xact_lock(2026, 1);
CREATE SCHEMA IF NOT EXISTS mem0app AUTHORIZATION mem0app;
SET LOCAL search_path TO mem0app;
DO $$
BEGIN
    IF current_schema() IS NULL OR EXISTS (SELECT 1 FROM pg_tables WHERE schemaname=current_schema()) THEN
        RAISE EXCEPTION 'PersonaInsight requires an empty application schema';
    END IF;
END $$;

-- core/01_system.sql
CREATE TABLE IF NOT EXISTS spark_persona_core_schema_version (
    version integer PRIMARY KEY, applied_at timestamptz DEFAULT current_timestamp
);
CREATE TABLE IF NOT EXISTS spark_persona_core_system_config (
    key varchar(255) PRIMARY KEY, value text NOT NULL, updated_at timestamptz NOT NULL
);
INSERT INTO spark_persona_core_schema_version(version) VALUES (1), (2), (3), (4), (5);

-- console/01_auth.sql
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

-- core/02_source.sql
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

-- core/03_sync.sql
CREATE TABLE IF NOT EXISTS spark_persona_core_sync_user_state (
    owner_id text, key text, value text NOT NULL, PRIMARY KEY(owner_id,key)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_sync_task (
    owner_id text, version text, state text, attempt_count integer, next_retry_at double precision,
    error_message text, created_at timestamptz DEFAULT current_timestamp,
    updated_at timestamptz DEFAULT current_timestamp, PRIMARY KEY(owner_id,version)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_sync_pending_user (
    owner_id text PRIMARY KEY, changed_at timestamp NOT NULL, priority integer NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS spark_persona_core_sync_source_state (
    owner_id text, source_id text, source_version bigint NOT NULL,
    synced_version bigint NOT NULL DEFAULT 0, deleted boolean NOT NULL DEFAULT false,
    PRIMARY KEY(owner_id,source_id)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_sync_audit_log (
    audit_id bigserial PRIMARY KEY, owner_id text NOT NULL, version text NOT NULL,
    watermark bigint NOT NULL, state text NOT NULL, counters text NOT NULL,
    error_message text, created_at timestamptz DEFAULT current_timestamp
);
CREATE INDEX IF NOT EXISTS spark_persona_core_sync_audit_log_owner_idx ON spark_persona_core_sync_audit_log(owner_id,audit_id);
CREATE INDEX IF NOT EXISTS spark_persona_core_sync_audit_log_owner_time_idx ON spark_persona_core_sync_audit_log(owner_id,created_at);
CREATE INDEX IF NOT EXISTS spark_persona_core_sync_audit_log_time_idx ON spark_persona_core_sync_audit_log(created_at);
CREATE INDEX IF NOT EXISTS spark_persona_core_sync_pending_user_priority_idx ON spark_persona_core_sync_pending_user(priority,changed_at);

-- core/04_memory.sql
CREATE TABLE IF NOT EXISTS spark_persona_core_memory_history (
    id text PRIMARY KEY, memory_id text, old_memory text, new_memory text,
    event text, created_at text, updated_at text, is_deleted integer,
    actor_id text, role text, ordinal bigserial
);
CREATE INDEX IF NOT EXISTS spark_persona_core_memory_history_memory_idx ON spark_persona_core_memory_history(memory_id);
CREATE TABLE IF NOT EXISTS spark_persona_core_memory_message (
    id text PRIMARY KEY, session_scope text, role text, content text, name text,
    created_at text, ordinal bigserial
);
CREATE INDEX IF NOT EXISTS spark_persona_core_memory_message_session_idx ON spark_persona_core_memory_message(session_scope, ordinal);
CREATE TABLE IF NOT EXISTS spark_persona_core_memory_source_ref (
    owner_id text, source_id text, memory_id text, knowledge_level text NOT NULL,
    PRIMARY KEY(owner_id,source_id,memory_id)
);
CREATE INDEX IF NOT EXISTS spark_persona_core_memory_source_ref_memory_idx ON spark_persona_core_memory_source_ref(owner_id,memory_id);
CREATE TABLE IF NOT EXISTS spark_persona_core_memory_delete_task (
    owner_id text, subject text NOT NULL, memory_id text,
    created_at timestamptz DEFAULT current_timestamp, completed_at timestamptz,
    PRIMARY KEY(owner_id,memory_id)
);
CREATE TABLE IF NOT EXISTS spark_persona_core_memory_retrieval_daily (
    tenant text NOT NULL, retrieval_day date NOT NULL, calls bigint NOT NULL,
    PRIMARY KEY(tenant,retrieval_day)
);

-- core/05_profile.sql
CREATE TABLE IF NOT EXISTS spark_persona_core_profile_compute_state (
    owner_id text NOT NULL REFERENCES spark_persona_core_source_revision(owner_id) ON DELETE CASCADE,
    object_type text NOT NULL CHECK (object_type IN ('observation','profile')),
    object_code text NOT NULL,
    rule_version integer NOT NULL CHECK (rule_version > 0),
    input_hash text NOT NULL,
    output_hash text NOT NULL,
    last_event_no bigint NOT NULL,
    last_compute_at timestamptz NOT NULL DEFAULT current_timestamp,
    next_compute_at timestamptz,
    dirty boolean NOT NULL DEFAULT false,
    status text NOT NULL CHECK (status IN ('pending','running','succeeded','failed')),
    PRIMARY KEY(owner_id,object_type,object_code)
);
CREATE INDEX IF NOT EXISTS spark_persona_core_profile_compute_state_due_idx ON spark_persona_core_profile_compute_state(next_compute_at,owner_id)
    WHERE next_compute_at IS NOT NULL;
COMMENT ON TABLE spark_persona_core_profile_compute_state IS '每个用户主体、观察方向或画像最近成功计算的进度与下次到期时间';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.owner_id IS '用户主体键，关联 spark_persona_core_source_revision，删除主体时级联清理';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.object_type IS '计算对象类型，observation 观察方向或 profile 画像';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.object_code IS '配置中的稳定对象编码，独立于显示名称';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.rule_version IS '最近成功使用的规则版本';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.input_hash IS '有效输入、规则和相关运行参数的摘要';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.output_hash IS '结果文本、主题和证据引用的摘要';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.last_event_no IS '该对象上次成功计算包含的来源事件水位';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.last_compute_at IS '该对象最近成功计算时间';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.next_compute_at IS '下次时间窗口或证据有效性变化的业务时间，可为空';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.dirty IS '该对象是否需要重算，未分派的来源变化由 spark_persona_core_sync_pending_user 管理';
COMMENT ON COLUMN spark_persona_core_profile_compute_state.status IS '对象状态，pending 待计算、running 计算中、succeeded 成功、failed 失败';
CREATE TABLE IF NOT EXISTS spark_persona_core_profile_user_activity (
 owner_id text PRIMARY KEY, accessed_at double precision NOT NULL, consumed_at double precision DEFAULT 0 NOT NULL
);
CREATE INDEX IF NOT EXISTS spark_persona_core_profile_user_activity_dirty_idx ON spark_persona_core_profile_user_activity(accessed_at) WHERE accessed_at>consumed_at;

-- core/06_schedule.sql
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

-- core/07_auth.sql
CREATE TABLE IF NOT EXISTS spark_persona_core_auth_api_key (
    id uuid PRIMARY KEY, key_prefix varchar(12) NOT NULL, key_hash text NOT NULL,
    label varchar(255) NOT NULL,
    created_by uuid NOT NULL REFERENCES spark_persona_console_auth_account(id) ON DELETE CASCADE,
    last_used_at timestamptz, revoked_at timestamptz, created_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS spark_persona_core_auth_api_key_prefix_idx ON spark_persona_core_auth_api_key(key_prefix);

-- core/08_mcp.sql
CREATE TABLE IF NOT EXISTS spark_persona_core_mcp_call_log (
    id uuid PRIMARY KEY, tenant_id text NOT NULL, called_at timestamptz NOT NULL,
    uid text NOT NULL, w3id text, client_id text NOT NULL, tool_name text NOT NULL,
    status text NOT NULL, duration_ms integer NOT NULL, result_count integer,
    requested_fields integer, returned_fields integer, error_code text, request_id text NOT NULL
);
CREATE INDEX IF NOT EXISTS mcp_calls_time ON spark_persona_core_mcp_call_log(tenant_id,called_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS mcp_calls_user ON spark_persona_core_mcp_call_log(tenant_id,uid,called_at DESC);
CREATE TABLE IF NOT EXISTS spark_persona_core_mcp_hourly (
    tenant_id text NOT NULL, hour_at timestamptz NOT NULL, uid text NOT NULL, w3id text NOT NULL,
    client_id text NOT NULL, tool_name text NOT NULL, status text NOT NULL,
    bucket_ms integer NOT NULL, calls bigint NOT NULL, total_ms bigint NOT NULL,
    PRIMARY KEY(tenant_id,hour_at,uid,w3id,client_id,tool_name,status,bucket_ms)
);

-- core/09_vector.sql
CREATE TABLE spark_persona_core_memory_vector_4945b24d5de5 (
    id varchar(128) PRIMARY KEY, subject text, day_key integer,
    event_ms bigint NOT NULL, payload jsonb NOT NULL,
    embedding vector(1024) NOT NULL, body text NOT NULL
) WITH (storage_type=astore);
CREATE INDEX spark_persona_core_memory_vector_4945b24d5de5_scope ON spark_persona_core_memory_vector_4945b24d5de5(subject,day_key);
CREATE INDEX spark_persona_core_memory_vector_4945b24d5de5_bm ON spark_persona_core_memory_vector_4945b24d5de5 USING bm25(body);

-- 应用表属主
ALTER TABLE mem0app.spark_persona_core_schema_version OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_system_config OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_console_auth_account OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_console_auth_refresh_token OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_source_revision OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_source_record OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_source_change_log OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_source_overview OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_sync_user_state OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_sync_task OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_sync_pending_user OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_sync_source_state OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_sync_audit_log OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_memory_history OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_memory_message OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_memory_source_ref OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_memory_delete_task OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_memory_retrieval_daily OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_profile_compute_state OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_profile_user_activity OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_schedule_batch OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_schedule_queue OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_schedule_execution OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_schedule_model_call OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_schedule_policy_revision OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_schedule_policy_runtime OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_schedule_lease OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_auth_api_key OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_mcp_call_log OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_mcp_hourly OWNER TO mem0app;
ALTER TABLE mem0app.spark_persona_core_memory_vector_4945b24d5de5 OWNER TO mem0app;

-- 两张来源表均已存在时跳过整个来源模块，包括权限、索引和触发器。
DO $sources$
DECLARE
    existing_tables integer;
BEGIN
    SELECT count(*) INTO existing_tables FROM pg_tables
    WHERE schemaname='spark' AND tablename IN
        ('spark_ai_assistant_user_portrait','spark_ai_assistant_user_portrait_feed');
    IF existing_tables = 1 THEN
        RAISE EXCEPTION 'Incomplete spark source schema. Check both source tables.';
    ELSIF existing_tables = 0 THEN
        CREATE SCHEMA IF NOT EXISTS spark AUTHORIZATION spark;
        CREATE TABLE IF NOT EXISTS spark.spark_ai_assistant_user_portrait (
         uid bigint PRIMARY KEY, w3id varchar NOT NULL, name varchar NOT NULL,
         portrait_data jsonb, is_flash smallint DEFAULT 0 CHECK (is_flash IN (0,1)),
         del_flag smallint DEFAULT 0 CHECK (del_flag IN (0,1)),
         update_time varchar(255) DEFAULT CURRENT_TIMESTAMP::varchar, last_login_time varchar(255)
        );
        CREATE TABLE IF NOT EXISTS spark.spark_ai_assistant_user_portrait_feed (
         id bigint PRIMARY KEY, uid bigint NOT NULL,
         update_time varchar(255) DEFAULT CURRENT_TIMESTAMP::varchar,
         is_flash smallint DEFAULT 0 CHECK (is_flash IN (0,1)),
         del_flag smallint DEFAULT 0 CHECK (del_flag IN (0,1)),
         type smallint CHECK (type BETWEEN 1 AND 12),
         uni_entity_id varchar(255), source_id varchar(255), entity_context text
        );
        ALTER TABLE spark.spark_ai_assistant_user_portrait OWNER TO spark;
        ALTER TABLE spark.spark_ai_assistant_user_portrait_feed OWNER TO spark;
        CREATE INDEX IF NOT EXISTS portrait_feed_uid ON spark.spark_ai_assistant_user_portrait_feed(uid,id);
        CREATE INDEX IF NOT EXISTS portrait_feed_pending ON spark.spark_ai_assistant_user_portrait_feed(is_flash,uid);
        CREATE INDEX IF NOT EXISTS portrait_pending ON spark.spark_ai_assistant_user_portrait(is_flash,uid);
        COMMENT ON TABLE spark.spark_ai_assistant_user_portrait IS 'AI助手用户画像数据';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait.uid IS '主键，用户uid';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait.portrait_data IS '画像数据json';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait.is_flash IS '0待同步，1已同步';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait.del_flag IS '0未删除，1删除';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait.update_time IS '修改时间';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait.last_login_time IS '上游最近登录时间，支持 Unix 秒、毫秒或 ISO 8601 日期时间字符串';
        COMMENT ON TABLE spark.spark_ai_assistant_user_portrait_feed IS 'AI助手用户行为';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.id IS '主键';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.uid IS '用户uid';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.update_time IS '修改时间';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.is_flash IS '0待同步，1已同步';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.del_flag IS '0未删除，1删除';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.type IS '1浏览，2评论，3收藏，4点赞，5发布，6分享，7火花奖，8难题揭榜，9根技术领军成员，10技术货架负责人，11创新先锋，12报名';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.uni_entity_id IS 'entity表的id';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.source_id IS '源id';
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.entity_context IS '行为上下文（标题、摘要、评论或职责等，不含文章正文）';
        CREATE FUNCTION spark.mark_dirty() RETURNS trigger AS $$
        BEGIN
         IF NEW.uid <> OLD.uid THEN RAISE EXCEPTION 'uid cannot change'; END IF;
         IF TG_ARGV[0]='feed' THEN
           IF NEW.id <> OLD.id THEN RAISE EXCEPTION 'id cannot change'; END IF;
         END IF;
         NEW.is_flash := 0;
         IF NEW.update_time IS NOT DISTINCT FROM OLD.update_time THEN
           NEW.update_time := clock_timestamp()::varchar;
         END IF;
         RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER portrait_changed BEFORE UPDATE OF uid,w3id,name,portrait_data,del_flag,update_time,last_login_time
        ON spark.spark_ai_assistant_user_portrait FOR EACH ROW EXECUTE PROCEDURE spark.mark_dirty('profile');
        CREATE TRIGGER feed_changed BEFORE UPDATE OF id,uid,type,uni_entity_id,source_id,entity_context,del_flag,update_time
        ON spark.spark_ai_assistant_user_portrait_feed FOR EACH ROW EXECUTE PROCEDURE spark.mark_dirty('feed');
        GRANT USAGE ON SCHEMA spark TO mem0app;
        GRANT SELECT,INSERT,UPDATE ON spark.spark_ai_assistant_user_portrait,spark.spark_ai_assistant_user_portrait_feed TO mem0app;
    END IF;
END $sources$;

COMMIT;
