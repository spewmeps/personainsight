-- Mem0 | 2026-12-25 | openGauss Lite 8.0.0-RC1
-- 仅限空库。历史结构按版本 3 更新表名，结构来自 gs_dump，末尾补充项目中文注释。无业务数据、角色和授权。
--
-- openGauss database dump
--


SET statement_timeout = 0;
SET xmloption = content;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SET check_function_bodies = false;
SET lockwait_timeout = '0';
SET client_min_messages = warning;

--
-- Name: BEHAVIORCOMPAT; Type: BEHAVIORCOMPAT; Schema: -; Owner: -
--

SET behavior_compat_options = 'sql_mode_full_group';


--
-- Name: LENGTHSEMANTICS; Type: LENGTHSEMANTICS; Schema: -; Owner: -
--

SET nls_length_semantics = 'byte';


--
-- Name: mem0app; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA mem0app;


--
-- Name: spark2012; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA spark2012;


SET search_path = spark2012;

--
-- Name: mark_dirty(); Type: FUNCTION; Schema: spark2012; Owner: -
--

CREATE FUNCTION mark_dirty() RETURNS trigger
    LANGUAGE plpgsql NOT SHIPPABLE
 AS $$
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
$$;


SET search_path = mem0app;

SET default_tablespace = '';

SET default_with_oids = false;

--
-- Name: spark_admin_api_keys; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_admin_api_keys (
    id uuid NOT NULL,
    key_prefix character varying(12) NOT NULL,
    key_hash text NOT NULL,
    label character varying(255) NOT NULL,
    created_by uuid NOT NULL,
    last_used_at timestamp with time zone,
    revoked_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_memory_history; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_memory_history (
    id text NOT NULL,
    memory_id text,
    old_memory text,
    new_memory text,
    event text,
    created_at text,
    updated_at text,
    is_deleted integer,
    actor_id text,
    role text,
    ordinal bigint NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: history_ordinal_seq; Type: SEQUENCE; Schema: mem0app; Owner: -
--

CREATE  SEQUENCE history_ordinal_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
    SESSION;


--
-- Name: history_ordinal_seq; Type: LARGE SEQUENCE OWNED BY; Schema: mem0app; Owner: -
--

ALTER  SEQUENCE history_ordinal_seq OWNED BY spark_memory_history.ordinal;


--
-- Name: spark_legacy_history; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_legacy_history (
    scope text NOT NULL,
    id text NOT NULL,
    memory_id text,
    old_memory text,
    new_memory text,
    event text,
    created_at text,
    updated_at text,
    is_deleted integer,
    actor_id text,
    role text,
    ordinal bigint NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_legacy_messages; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_legacy_messages (
    scope text NOT NULL,
    id text NOT NULL,
    session_scope text,
    role text,
    content text,
    name text,
    created_at text,
    ordinal bigint NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_mem0_site_4945b24d5de5; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_mem0_site_4945b24d5de5 (
    id character varying(128) NOT NULL,
    subject text,
    day_key integer,
    event_ms bigint NOT NULL,
    payload jsonb NOT NULL,
    embedding vector(1024) NOT NULL,
    body text NOT NULL
)
WITH (orientation=row, storage_type=astore, compression=no, toast.storage_type=astore);


--
-- Name: spark_memory_delete_task; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_memory_delete_task (
    owner_id text NOT NULL,
    subject text NOT NULL,
    memory_id text NOT NULL,
    created_at timestamp with time zone DEFAULT pg_systimestamp(),
    completed_at timestamp with time zone
)
WITH (orientation=row, compression=no);


--
-- Name: spark_memory_source_ref; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_memory_source_ref (
    owner_id text NOT NULL,
    source_id text NOT NULL,
    memory_id text NOT NULL,
    knowledge_level text NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_memory_sync_audit; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_memory_sync_audit (
    audit_id bigint NOT NULL,
    owner_id text NOT NULL,
    version text NOT NULL,
    watermark bigint NOT NULL,
    state text NOT NULL,
    counters text NOT NULL,
    error text,
    created_at timestamp with time zone DEFAULT pg_systimestamp()
)
WITH (orientation=row, compression=no);


--
-- Name: memory_sync_audit_audit_id_seq; Type: SEQUENCE; Schema: mem0app; Owner: -
--

CREATE  SEQUENCE memory_sync_audit_audit_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
    SESSION;


--
-- Name: memory_sync_audit_audit_id_seq; Type: LARGE SEQUENCE OWNED BY; Schema: mem0app; Owner: -
--

ALTER  SEQUENCE memory_sync_audit_audit_id_seq OWNED BY spark_memory_sync_audit.audit_id;


--
-- Name: spark_memory_sync_state; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_memory_sync_state (
    owner_id text NOT NULL,
    source_id text NOT NULL,
    source_version bigint NOT NULL,
    synced_version bigint DEFAULT 0 NOT NULL,
    deleted boolean DEFAULT false NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_memory_messages; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_memory_messages (
    id text NOT NULL,
    session_scope text,
    role text,
    content text,
    name text,
    created_at text,
    ordinal bigint NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: messages_ordinal_seq; Type: SEQUENCE; Schema: mem0app; Owner: -
--

CREATE  SEQUENCE messages_ordinal_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
    SESSION;


--
-- Name: messages_ordinal_seq; Type: LARGE SEQUENCE OWNED BY; Schema: mem0app; Owner: -
--

ALTER  SEQUENCE messages_ordinal_seq OWNED BY spark_memory_messages.ordinal;


--
-- Name: spark_profile_activity; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_profile_activity (
    owner_id text NOT NULL,
    accessed double precision NOT NULL,
    consumed double precision DEFAULT 0 NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_profile_batch; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_profile_batch (
    tenant text NOT NULL,
    batch text NOT NULL,
    started double precision,
    total bigint DEFAULT 0
)
WITH (orientation=row, compression=no);


--
-- Name: spark_profile_call; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_profile_call (
    tenant text,
    execution_id bigint,
    started double precision
)
WITH (orientation=row, compression=no);


--
-- Name: spark_profile_execution; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_profile_execution (
    id bigint NOT NULL,
    tenant text NOT NULL,
    owner_id text,
    uid text,
    dataset text,
    batch text,
    lane text,
    level_no integer,
    source_kind text,
    mode text,
    state text,
    first_seen double precision,
    due double precision,
    started double precision NOT NULL,
    finished double precision,
    version text,
    attempt integer,
    calls integer DEFAULT 0,
    error text,
    details text
)
WITH (orientation=row, compression=no);


--
-- Name: profile_execution_id_seq; Type: SEQUENCE; Schema: mem0app; Owner: -
--

CREATE  SEQUENCE profile_execution_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
    SESSION;


--
-- Name: profile_execution_id_seq; Type: LARGE SEQUENCE OWNED BY; Schema: mem0app; Owner: -
--

ALTER  SEQUENCE profile_execution_id_seq OWNED BY spark_profile_execution.id;


--
-- Name: spark_profile_policy_revision; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_profile_policy_revision (
    tenant text NOT NULL,
    revision bigint NOT NULL,
    config_text text NOT NULL,
    actor text NOT NULL,
    saved_at double precision NOT NULL,
    restored_from bigint
)
WITH (orientation=row, compression=no);


--
-- Name: spark_profile_policy_runtime; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_profile_policy_runtime (
    tenant text NOT NULL,
    revision bigint NOT NULL,
    config_text text NOT NULL,
    checked_at double precision NOT NULL,
    error text,
    overrides text NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_profile_queue; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_profile_queue (
    owner_id text NOT NULL,
    tenant text NOT NULL,
    uid text NOT NULL,
    dataset text NOT NULL,
    level_no integer NOT NULL,
    source_kind text NOT NULL,
    batch text,
    group_no integer DEFAULT 0,
    first_seen double precision NOT NULL,
    last_seen double precision NOT NULL,
    due double precision,
    ready double precision NOT NULL,
    retry_at double precision DEFAULT 0,
    failures integer DEFAULT 0,
    state text DEFAULT 'queued'::text,
    signal_key text,
    activity double precision DEFAULT 0
)
WITH (orientation=row, compression=no);


--
-- Name: spark_admin_refresh_token_jtis; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_admin_refresh_token_jtis (
    jti uuid NOT NULL,
    user_id uuid NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    used_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_admin_request_logs; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_admin_request_logs (
    id uuid NOT NULL,
    method character varying(16) NOT NULL,
    path character varying(512) NOT NULL,
    status_code integer NOT NULL,
    latency_ms double precision NOT NULL,
    auth_type character varying(32) NOT NULL,
    created_at timestamp with time zone NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_admin_settings; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_admin_settings (
    key character varying(255) NOT NULL,
    value text NOT NULL,
    updated_at timestamp with time zone NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_site_change_log; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_site_change_log (
    event_no bigint NOT NULL,
    owner_id text NOT NULL,
    source_id text NOT NULL,
    source_version bigint NOT NULL,
    operation text NOT NULL,
    checksum text NOT NULL,
    created_at timestamp with time zone DEFAULT pg_systimestamp(),
    confirmed_at timestamp with time zone
)
WITH (orientation=row, compression=no);


--
-- Name: site_change_log_event_no_seq; Type: SEQUENCE; Schema: mem0app; Owner: -
--

CREATE  SEQUENCE site_change_log_event_no_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
    SESSION;


--
-- Name: site_change_log_event_no_seq; Type: LARGE SEQUENCE OWNED BY; Schema: mem0app; Owner: -
--

ALTER  SEQUENCE site_change_log_event_no_seq OWNED BY spark_site_change_log.event_no;


--
-- Name: spark_site_docs; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_site_docs (
    owner_id text NOT NULL,
    id text NOT NULL,
    body text NOT NULL,
    ordinal bigint NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: site_docs_ordinal_seq; Type: SEQUENCE; Schema: mem0app; Owner: -
--

CREATE  SEQUENCE site_docs_ordinal_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
    SESSION;


--
-- Name: site_docs_ordinal_seq; Type: LARGE SEQUENCE OWNED BY; Schema: mem0app; Owner: -
--

ALTER  SEQUENCE site_docs_ordinal_seq OWNED BY spark_site_docs.ordinal;


--
-- Name: spark_site_jobs; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_site_jobs (
    owner_id text NOT NULL,
    version text NOT NULL,
    state text,
    attempt integer,
    next_retry double precision,
    error text,
    created_at timestamp with time zone DEFAULT pg_systimestamp(),
    updated_at timestamp with time zone DEFAULT pg_systimestamp()
)
WITH (orientation=row, compression=no);


--
-- Name: spark_site_pending; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_site_pending (
    owner_id text NOT NULL,
    changed_at timestamp without time zone NOT NULL,
    priority integer DEFAULT 1 NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_site_request_context; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_site_request_context (
    request_id uuid NOT NULL,
    trace_id text NOT NULL,
    subject text,
    business_user_id text,
    dataset text,
    request_type text NOT NULL,
    task_id text,
    created_at timestamp with time zone DEFAULT pg_systimestamp()
)
WITH (orientation=row, compression=no);


--
-- Name: spark_site_request_payload; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_site_request_payload (
    request_id uuid NOT NULL,
    tenant text NOT NULL,
    request_input text NOT NULL,
    response_output text NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_site_revision; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_site_revision (
    owner_id text NOT NULL,
    revision bigint DEFAULT 0 NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_site_settings; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_site_settings (
    owner_id text NOT NULL,
    key text NOT NULL,
    value text NOT NULL
)
WITH (orientation=row, compression=no);


--
-- Name: spark_admin_users; Type: TABLE; Schema: mem0app; Owner: -; Tablespace:
--

CREATE TABLE spark_admin_users (
    id uuid NOT NULL,
    name character varying(255) NOT NULL,
    email character varying(255) NOT NULL,
    password_hash text NOT NULL,
    role character varying(20) NOT NULL,
    created_at timestamp with time zone NOT NULL,
    last_login_at timestamp with time zone
)
WITH (orientation=row, compression=no);


SET search_path = spark2012;

--
-- Name: spark_ai_assistant_user_portrait; Type: TABLE; Schema: spark2012; Owner: -; Tablespace:
--

CREATE TABLE spark_ai_assistant_user_portrait (
    uid bigint NOT NULL,
    w3id character varying NOT NULL,
    name character varying NOT NULL,
    portrait_data jsonb,
    is_flash smallint DEFAULT 0,
    del_flag smallint DEFAULT 0,
    update_time character varying(255) DEFAULT (pg_systimestamp())::character varying,
    last_login_time bigint,
    CONSTRAINT spark_ai_assistant_user_portrait_del_flag_check CHECK ((del_flag = ANY (ARRAY[0, 1]))),
    CONSTRAINT spark_ai_assistant_user_portrait_is_flash_check CHECK ((is_flash = ANY (ARRAY[0, 1])))
)
WITH (orientation=row, compression=no);


--
-- Name: TABLE spark_ai_assistant_user_portrait; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON TABLE spark_ai_assistant_user_portrait IS 'AI助手用户画像数据';


--
-- Name: COLUMN spark_ai_assistant_user_portrait.uid; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait.uid IS '主键，用户uid';


--
-- Name: COLUMN spark_ai_assistant_user_portrait.portrait_data; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait.portrait_data IS '画像数据json';


--
-- Name: COLUMN spark_ai_assistant_user_portrait.is_flash; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait.is_flash IS '0待同步，1已同步';


--
-- Name: COLUMN spark_ai_assistant_user_portrait.del_flag; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait.del_flag IS '0未删除，1删除';


--
-- Name: COLUMN spark_ai_assistant_user_portrait.update_time; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait.update_time IS '修改时间';


--
-- Name: spark_ai_assistant_user_portrait_feed; Type: TABLE; Schema: spark2012; Owner: -; Tablespace:
--

CREATE TABLE spark_ai_assistant_user_portrait_feed (
    id bigint NOT NULL,
    uid bigint NOT NULL,
    update_time character varying(255) DEFAULT (pg_systimestamp())::character varying,
    is_flash smallint DEFAULT 0,
    del_flag smallint DEFAULT 0,
    type smallint,
    uni_entity_id character varying(255),
    source_id character varying(255),
    feed_data jsonb,
    entity_context character varying(255),
    CONSTRAINT spark_ai_assistant_user_portrait_feed_del_flag_check CHECK ((del_flag = ANY (ARRAY[0, 1]))),
    CONSTRAINT spark_ai_assistant_user_portrait_feed_is_flash_check CHECK ((is_flash = ANY (ARRAY[0, 1]))),
    CONSTRAINT spark_ai_assistant_user_portrait_feed_type_check CHECK (((type >= 1) AND (type <= 11)))
)
WITH (orientation=row, compression=no);


--
-- Name: TABLE spark_ai_assistant_user_portrait_feed; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON TABLE spark_ai_assistant_user_portrait_feed IS 'AI助手用户行为';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.id; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.id IS '主键';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.uid; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.uid IS '用户uid';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.update_time; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.update_time IS '修改时间';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.is_flash; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.is_flash IS '0待同步，1已同步';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.del_flag; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.del_flag IS '0未删除，1删除';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.type; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.type IS '1浏览，2评论，3收藏，4点赞，5发布，6分享，7火花奖，8难题揭榜，9根技术领军成员，10技术货架负责人，11创新先锋';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.uni_entity_id; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.uni_entity_id IS 'entity表的id';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.source_id; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.source_id IS '源id';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.feed_data; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.feed_data IS '行为及关联实体内容快照';


--
-- Name: COLUMN spark_ai_assistant_user_portrait_feed.entity_context; Type: COMMENT; Schema: spark2012; Owner: -
--

COMMENT ON COLUMN spark_ai_assistant_user_portrait_feed.entity_context IS '行为上下文（标题、摘要、评论或职责等，不含文章正文）';


SET search_path = mem0app;

--
-- Name: ordinal; Type: DEFAULT; Schema: mem0app; Owner: -
--

ALTER TABLE spark_memory_history ALTER COLUMN ordinal SET DEFAULT nextval('history_ordinal_seq'::regclass);


--
-- Name: audit_id; Type: DEFAULT; Schema: mem0app; Owner: -
--

ALTER TABLE spark_memory_sync_audit ALTER COLUMN audit_id SET DEFAULT nextval('memory_sync_audit_audit_id_seq'::regclass);


--
-- Name: ordinal; Type: DEFAULT; Schema: mem0app; Owner: -
--

ALTER TABLE spark_memory_messages ALTER COLUMN ordinal SET DEFAULT nextval('messages_ordinal_seq'::regclass);


--
-- Name: id; Type: DEFAULT; Schema: mem0app; Owner: -
--

ALTER TABLE spark_profile_execution ALTER COLUMN id SET DEFAULT nextval('profile_execution_id_seq'::regclass);


--
-- Name: event_no; Type: DEFAULT; Schema: mem0app; Owner: -
--

ALTER TABLE spark_site_change_log ALTER COLUMN event_no SET DEFAULT nextval('site_change_log_event_no_seq'::regclass);


--
-- Name: ordinal; Type: DEFAULT; Schema: mem0app; Owner: -
--

ALTER TABLE spark_site_docs ALTER COLUMN ordinal SET DEFAULT nextval('site_docs_ordinal_seq'::regclass);


--
-- Name: api_keys_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_admin_api_keys
    ADD CONSTRAINT api_keys_pkey PRIMARY KEY  (id);


--
-- Name: history_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_memory_history
    ADD CONSTRAINT history_pkey PRIMARY KEY  (id);


--
-- Name: legacy_history_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_legacy_history
    ADD CONSTRAINT legacy_history_pkey PRIMARY KEY  (scope, id);


--
-- Name: legacy_messages_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_legacy_messages
    ADD CONSTRAINT legacy_messages_pkey PRIMARY KEY  (scope, id);


--
-- Name: spark_mem0_site_4945b24d5de5_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_mem0_site_4945b24d5de5
    ADD CONSTRAINT spark_mem0_site_4945b24d5de5_pkey PRIMARY KEY  (id);


--
-- Name: memory_delete_task_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_memory_delete_task
    ADD CONSTRAINT memory_delete_task_pkey PRIMARY KEY  (owner_id, memory_id);


--
-- Name: memory_source_ref_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_memory_source_ref
    ADD CONSTRAINT memory_source_ref_pkey PRIMARY KEY  (owner_id, source_id, memory_id);


--
-- Name: memory_sync_audit_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_memory_sync_audit
    ADD CONSTRAINT memory_sync_audit_pkey PRIMARY KEY  (audit_id);


--
-- Name: memory_sync_state_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_memory_sync_state
    ADD CONSTRAINT memory_sync_state_pkey PRIMARY KEY  (owner_id, source_id);


--
-- Name: messages_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_memory_messages
    ADD CONSTRAINT messages_pkey PRIMARY KEY  (id);


--
-- Name: profile_activity_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_profile_activity
    ADD CONSTRAINT profile_activity_pkey PRIMARY KEY  (owner_id);


--
-- Name: profile_batch_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_profile_batch
    ADD CONSTRAINT profile_batch_pkey PRIMARY KEY  (tenant, batch);


--
-- Name: profile_execution_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_profile_execution
    ADD CONSTRAINT profile_execution_pkey PRIMARY KEY  (id);


--
-- Name: profile_policy_revision_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_profile_policy_revision
    ADD CONSTRAINT profile_policy_revision_pkey PRIMARY KEY  (tenant, revision);


--
-- Name: profile_policy_runtime_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_profile_policy_runtime
    ADD CONSTRAINT profile_policy_runtime_pkey PRIMARY KEY  (tenant);


--
-- Name: profile_queue_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_profile_queue
    ADD CONSTRAINT profile_queue_pkey PRIMARY KEY  (owner_id);


--
-- Name: refresh_token_jtis_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_admin_refresh_token_jtis
    ADD CONSTRAINT refresh_token_jtis_pkey PRIMARY KEY  (jti);


--
-- Name: request_logs_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_admin_request_logs
    ADD CONSTRAINT request_logs_pkey PRIMARY KEY  (id);


--
-- Name: settings_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_admin_settings
    ADD CONSTRAINT settings_pkey PRIMARY KEY  (key);


--
-- Name: site_change_log_owner_id_source_id_source_version_key; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_site_change_log
    ADD CONSTRAINT site_change_log_owner_id_source_id_source_version_key UNIQUE (owner_id, source_id, source_version);


--
-- Name: site_change_log_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_site_change_log
    ADD CONSTRAINT site_change_log_pkey PRIMARY KEY  (event_no);


--
-- Name: site_docs_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_site_docs
    ADD CONSTRAINT site_docs_pkey PRIMARY KEY  (owner_id, id);


--
-- Name: site_jobs_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_site_jobs
    ADD CONSTRAINT site_jobs_pkey PRIMARY KEY  (owner_id, version);


--
-- Name: site_pending_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_site_pending
    ADD CONSTRAINT site_pending_pkey PRIMARY KEY  (owner_id);


--
-- Name: site_request_context_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_site_request_context
    ADD CONSTRAINT site_request_context_pkey PRIMARY KEY  (request_id);


--
-- Name: site_request_payload_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_site_request_payload
    ADD CONSTRAINT site_request_payload_pkey PRIMARY KEY  (request_id);


--
-- Name: site_revision_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_site_revision
    ADD CONSTRAINT site_revision_pkey PRIMARY KEY  (owner_id);


--
-- Name: site_settings_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_site_settings
    ADD CONSTRAINT site_settings_pkey PRIMARY KEY  (owner_id, key);


--
-- Name: users_pkey; Type: CONSTRAINT; Schema: mem0app; Owner: -; Tablespace:
--

ALTER TABLE spark_admin_users
    ADD CONSTRAINT users_pkey PRIMARY KEY  (id);


SET search_path = spark2012;

--
-- Name: spark_ai_assistant_user_portrait_feed_pkey; Type: CONSTRAINT; Schema: spark2012; Owner: -; Tablespace:
--

ALTER TABLE spark_ai_assistant_user_portrait_feed
    ADD CONSTRAINT spark_ai_assistant_user_portrait_feed_pkey PRIMARY KEY  (id);


--
-- Name: spark_ai_assistant_user_portrait_pkey; Type: CONSTRAINT; Schema: spark2012; Owner: -; Tablespace:
--

ALTER TABLE spark_ai_assistant_user_portrait
    ADD CONSTRAINT spark_ai_assistant_user_portrait_pkey PRIMARY KEY  (uid);


SET search_path = mem0app;

--
-- Name: audit_by_owner; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX audit_by_owner ON spark_memory_sync_audit USING btree (owner_id, audit_id) TABLESPACE pg_default;


--
-- Name: audit_by_time; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX audit_by_time ON spark_memory_sync_audit USING btree (owner_id, created_at) TABLESPACE pg_default;


--
-- Name: change_by_owner; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX change_by_owner ON spark_site_change_log USING btree (owner_id, event_no) TABLESPACE pg_default;


--
-- Name: changes_by_time; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX changes_by_time ON spark_site_change_log USING btree (owner_id, created_at) TABLESPACE pg_default;


--
-- Name: history_by_memory; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX history_by_memory ON spark_memory_history USING btree (memory_id) TABLESPACE pg_default;


--
-- Name: ix_users_email; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE UNIQUE INDEX ix_users_email ON spark_admin_users USING btree (email) TABLESPACE pg_default;


--
-- Name: spark_mem0_site_4945b24d5de5_bm; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX spark_mem0_site_4945b24d5de5_bm ON spark_mem0_site_4945b24d5de5 USING bm25 (body) WITH (dict_path='DEFAULT') TABLESPACE pg_default;


--
-- Name: spark_mem0_site_4945b24d5de5_scope; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX spark_mem0_site_4945b24d5de5_scope ON spark_mem0_site_4945b24d5de5 USING btree (subject, day_key) TABLESPACE pg_default;


--
-- Name: messages_by_session; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX messages_by_session ON spark_memory_messages USING btree (session_scope, ordinal) TABLESPACE pg_default;


--
-- Name: only_admin; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE UNIQUE INDEX only_admin ON spark_admin_users USING btree (role) TABLESPACE pg_default WHERE ((role)::text = 'admin'::text);


--
-- Name: profile_batch_runs; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX profile_batch_runs ON spark_profile_execution USING btree (tenant, batch, id) TABLESPACE pg_default;


--
-- Name: profile_call_time; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX profile_call_time ON spark_profile_call USING btree (tenant, started) TABLESPACE pg_default;


--
-- Name: profile_dirty_agent; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX profile_dirty_agent ON spark_profile_activity USING btree (accessed) TABLESPACE pg_default WHERE (accessed > consumed);


--
-- Name: profile_due; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX profile_due ON spark_profile_queue USING btree (tenant, state, level_no, due, group_no, activity) TABLESPACE pg_default;


--
-- Name: profile_init_order; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX profile_init_order ON spark_profile_queue USING btree (tenant, state, due, group_no, activity DESC, first_seen, owner_id) TABLESPACE pg_default WHERE (level_no >= 5);


--
-- Name: profile_p0_service; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX profile_p0_service ON spark_profile_execution USING btree (tenant, finished) TABLESPACE pg_default WHERE ((level_no = 0) AND (state = 'succeeded'::text));


--
-- Name: profile_runs; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX profile_runs ON spark_profile_execution USING btree (tenant, id) TABLESPACE pg_default;


--
-- Name: profile_user_runs; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX profile_user_runs ON spark_profile_execution USING btree (tenant, uid, id) TABLESPACE pg_default;


--
-- Name: ref_by_memory; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX ref_by_memory ON spark_memory_source_ref USING btree (owner_id, memory_id) TABLESPACE pg_default;


--
-- Name: site_request_by_task; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX site_request_by_task ON spark_site_request_context USING btree (task_id) TABLESPACE pg_default;


--
-- Name: site_request_by_user; Type: INDEX; Schema: mem0app; Owner: -; Tablespace:
--

CREATE INDEX site_request_by_user ON spark_site_request_context USING btree (subject, created_at) TABLESPACE pg_default;


SET search_path = spark2012;

--
-- Name: portrait_feed_pending; Type: INDEX; Schema: spark2012; Owner: -; Tablespace:
--

CREATE INDEX portrait_feed_pending ON spark_ai_assistant_user_portrait_feed USING btree (is_flash, uid) TABLESPACE pg_default;


--
-- Name: portrait_feed_uid; Type: INDEX; Schema: spark2012; Owner: -; Tablespace:
--

CREATE INDEX portrait_feed_uid ON spark_ai_assistant_user_portrait_feed USING btree (uid, id) TABLESPACE pg_default;


--
-- Name: portrait_pending; Type: INDEX; Schema: spark2012; Owner: -; Tablespace:
--

CREATE INDEX portrait_pending ON spark_ai_assistant_user_portrait USING btree (is_flash, uid) TABLESPACE pg_default;


--
-- Name: feed_changed; Type: TRIGGER; Schema: spark2012; Owner: -
--

CREATE TRIGGER feed_changed BEFORE UPDATE OF id, uid, type, uni_entity_id, source_id, feed_data, entity_context, del_flag, update_time ON spark_ai_assistant_user_portrait_feed FOR EACH ROW EXECUTE PROCEDURE mark_dirty('feed');



--
-- Name: portrait_changed; Type: TRIGGER; Schema: spark2012; Owner: -
--

CREATE TRIGGER portrait_changed BEFORE UPDATE OF uid, w3id, name, portrait_data, del_flag, update_time, last_login_time ON spark_ai_assistant_user_portrait FOR EACH ROW EXECUTE PROCEDURE mark_dirty('profile');



SET search_path = mem0app;

--
-- Name: api_keys_created_by_fkey; Type: FK CONSTRAINT; Schema: mem0app; Owner: -
--

ALTER TABLE spark_admin_api_keys
    ADD CONSTRAINT api_keys_created_by_fkey FOREIGN KEY (created_by) REFERENCES spark_admin_users(id) ON DELETE CASCADE;


--
-- Name: refresh_token_jtis_user_id_fkey; Type: FK CONSTRAINT; Schema: mem0app; Owner: -
--

ALTER TABLE spark_admin_refresh_token_jtis
    ADD CONSTRAINT refresh_token_jtis_user_id_fkey FOREIGN KEY (user_id) REFERENCES spark_admin_users(id) ON DELETE CASCADE;


--
-- Name: site_request_payload_request_id_fkey; Type: FK CONSTRAINT; Schema: mem0app; Owner: -
--

ALTER TABLE spark_site_request_payload
    ADD CONSTRAINT site_request_payload_request_id_fkey FOREIGN KEY (request_id) REFERENCES spark_site_request_context(request_id) ON DELETE CASCADE;


--
SET search_path = mem0app;

-- Additive migration. The existing outbox remains authoritative for unprocessed changes.
CREATE TABLE IF NOT EXISTS spark_memory_compute_state (
    owner_id text NOT NULL REFERENCES spark_site_revision(owner_id) ON DELETE CASCADE,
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
CREATE INDEX IF NOT EXISTS memory_compute_due ON spark_memory_compute_state(next_compute_at,owner_id)
    WHERE next_compute_at IS NOT NULL;
COMMENT ON TABLE spark_memory_compute_state IS '每个用户主体、观察方向或画像最近成功计算的进度与下次到期时间';
COMMENT ON COLUMN spark_memory_compute_state.owner_id IS '用户主体键，关联 spark_site_revision，删除主体时级联清理';
COMMENT ON COLUMN spark_memory_compute_state.object_type IS '计算对象类型，observation 观察方向或 profile 画像';
COMMENT ON COLUMN spark_memory_compute_state.object_code IS '配置中的稳定对象编码，独立于显示名称';
COMMENT ON COLUMN spark_memory_compute_state.rule_version IS '最近成功使用的规则版本';
COMMENT ON COLUMN spark_memory_compute_state.input_hash IS '有效输入、规则和相关运行参数的摘要';
COMMENT ON COLUMN spark_memory_compute_state.output_hash IS '结果文本、主题和证据引用的摘要';
COMMENT ON COLUMN spark_memory_compute_state.last_event_no IS '该对象上次成功计算包含的来源事件水位';
COMMENT ON COLUMN spark_memory_compute_state.last_compute_at IS '该对象最近成功计算时间';
COMMENT ON COLUMN spark_memory_compute_state.next_compute_at IS '下次时间窗口或证据有效性变化的业务时间，可为空';
COMMENT ON COLUMN spark_memory_compute_state.dirty IS '该对象是否需要重算，未分派的来源变化由 spark_site_pending 管理';
COMMENT ON COLUMN spark_memory_compute_state.status IS '对象状态，pending 待计算、running 计算中、succeeded 成功、failed 失败';

-- openGauss database dump complete
--

-- 中文数据字典（覆盖原有简短注释）
COMMENT ON TABLE spark2012.spark_ai_assistant_user_portrait IS '用户画像源表。每个 UID 一行。Worker 将快照拆成基本信息和分类来源记录，按 uid 配对行为表。';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.uid IS '网站业务用户 ID，与后台登录账号 UUID 分开';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.w3id IS '企业目录账号，未提供时可为空串';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.name IS '用户姓名，未提供时可为空串';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.portrait_data IS '完整画像 JSON，含 identity 与分类数组。兼容历史 messages，和 HTTP 日志分开存储';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.is_flash IS '同步标记，0 待处理，1 已确认。业务列更新时触发器置 0';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.del_flag IS '软删除标记，0 有效，1 删除并在同步时撤回';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.update_time IS '源行更新时间，以字符串保存，调度按时间解析';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.last_login_time IS '上游最近登录时间戳，初始化调度兼容 Unix 秒和毫秒';

COMMENT ON TABLE spark2012.spark_ai_assistant_user_portrait_feed IS '用户行为源表。每行表示一次行为。按 uid 汇入用户快照，id 是行为行标识，业务对象可被多次引用。';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.id IS '源行为主键，样本导入使用负数';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.uid IS '网站业务用户 ID，与后台登录账号 UUID 分开';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.update_time IS '源行更新时间，以字符串保存，调度按时间解析';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.is_flash IS '同步标记，0 待处理，1 已确认。业务列更新时触发器置 0';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.del_flag IS '软删除标记，0 有效，1 删除并在同步时撤回';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.type IS '1 浏览、2 评论、3 收藏、4 点赞、5 发布、6 分享、7 火花奖、8 难题揭榜、9 根技术领军或成员、10 技术货架负责人、11 创新先锋';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.uni_entity_id IS '关联实体编号，例如文章、帖子或项目编号';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.source_id IS '上游原始记录编号，供迁移和来源追溯';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.feed_data IS '结构化行为及实体快照，可含发生时间、分类和原始编号';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.entity_context IS '行为上下文，最多 255 字符，保存标题、摘要、评论或职责等，不含文章正文';

COMMENT ON TABLE mem0app.spark_site_docs IS '标准化来源记录。一行保存一个当前来源。业务发生时间通常取正文中的 occurred_at，录入时间取首条变更日志。';
COMMENT ON COLUMN mem0app.spark_site_docs.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_site_docs.id IS '来源 ID，如 profile、event、activity 或 chat 前缀的编号';
COMMENT ON COLUMN mem0app.spark_site_docs.body IS 'JSON 文本，保存规范化后的来源内容与业务属性';
COMMENT ON COLUMN mem0app.spark_site_docs.ordinal IS '全表递增的写入序号，同一时间下用于稳定排序';

COMMENT ON TABLE mem0app.spark_site_settings IS '用户级状态和发布清单。每个主体按键存储内部状态，读取时同时限定 owner_id 和 key。';
COMMENT ON COLUMN mem0app.spark_site_settings.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_site_settings.key IS '状态键，如 instance、published、blocked、withdrawn、spark_keys';
COMMENT ON COLUMN mem0app.spark_site_settings.value IS 'JSON 编码的值，类型依键而定。published 包含版本和记忆清单';

COMMENT ON TABLE mem0app.spark_site_revision IS '用户数据修订号。每个主体一行。写入事务锁定该行，业务变更递增修订号。';
COMMENT ON COLUMN mem0app.spark_site_revision.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_site_revision.revision IS '单调递增的修订计数，与同步任务版本摘要分开';

COMMENT ON TABLE mem0app.spark_site_change_log IS '来源变更流水。每次来源变更追加一行，来源版本唯一约束防止重复应用。同一主体的最大事件号构成同步水位。';
COMMENT ON COLUMN mem0app.spark_site_change_log.event_no IS '全局递增事件号，用于确定处理边界';
COMMENT ON COLUMN mem0app.spark_site_change_log.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_site_change_log.source_id IS '主体内的来源记录 ID，对应 spark_site_docs.id，删除后可保留该编号';
COMMENT ON COLUMN mem0app.spark_site_change_log.source_version IS '该来源的变更版本，从 1 开始递增';
COMMENT ON COLUMN mem0app.spark_site_change_log.operation IS '操作类型 INSERT、UPDATE 或 DELETE';
COMMENT ON COLUMN mem0app.spark_site_change_log.checksum IS '变更内容摘要，用于识别同版本重复提交或冲突';
COMMENT ON COLUMN mem0app.spark_site_change_log.created_at IS '变更入库时间，历史迁移可能使用回填时间';
COMMENT ON COLUMN mem0app.spark_site_change_log.confirmed_at IS '同步确认时间，空值表示尚未确认';

COMMENT ON TABLE mem0app.spark_memory_sync_state IS '来源同步进度。每个主体和来源保留一行最新进度，来源版本与已同步版本不同表示仍有变更。';
COMMENT ON COLUMN mem0app.spark_memory_sync_state.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_memory_sync_state.source_id IS '主体内的来源记录 ID，对应 spark_site_docs.id，删除后可保留该编号';
COMMENT ON COLUMN mem0app.spark_memory_sync_state.source_version IS '当前来源版本';
COMMENT ON COLUMN mem0app.spark_memory_sync_state.synced_version IS '已确认到的版本，初始为 0';
COMMENT ON COLUMN mem0app.spark_memory_sync_state.deleted IS '最新变更是否为删除，保留删除进度以防旧数据恢复';

COMMENT ON TABLE mem0app.spark_site_pending IS '待同步主体。每个主体最多一条待办。同一主体的多次变化合并处理，保留更紧急的优先级。';
COMMENT ON COLUMN mem0app.spark_site_pending.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_site_pending.changed_at IS '最近触发时间，以 UTC 写入无时区时间列';
COMMENT ON COLUMN mem0app.spark_site_pending.priority IS '0 撤回或权限变化，1 常规变化，2 维护对账。数值越小越优先';

COMMENT ON TABLE mem0app.spark_site_jobs IS '版本同步任务。每个主体和版本一行，同版本重试更新原任务。';
COMMENT ON COLUMN mem0app.spark_site_jobs.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_site_jobs.version IS '同步版本摘要，由主体、可见来源、时间边界和模型配置等共同决定';
COMMENT ON COLUMN mem0app.spark_site_jobs.state IS '执行状态，如 queued、running、succeeded、retry_wait、failed、superseded';
COMMENT ON COLUMN mem0app.spark_site_jobs.attempt IS '该版本尝试次数';
COMMENT ON COLUMN mem0app.spark_site_jobs.next_retry IS '下次允许重试的 Unix 秒，0 表示无延迟';
COMMENT ON COLUMN mem0app.spark_site_jobs.error IS '最近一次失败信息';
COMMENT ON COLUMN mem0app.spark_site_jobs.created_at IS '任务首次创建时间，早期记录可能缺失';
COMMENT ON COLUMN mem0app.spark_site_jobs.updated_at IS '最近一次任务状态更新时间';

COMMENT ON TABLE mem0app.spark_memory_sync_audit IS '同步审计流水。一次同步可留下多条阶段记录，按 audit_id 查看顺序。';
COMMENT ON COLUMN mem0app.spark_memory_sync_audit.audit_id IS '自增审计编号';
COMMENT ON COLUMN mem0app.spark_memory_sync_audit.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_memory_sync_audit.version IS '同步版本摘要，由主体、可见来源、时间边界和模型配置等共同决定';
COMMENT ON COLUMN mem0app.spark_memory_sync_audit.watermark IS '本次处理覆盖的最大变更事件号，空历史取 0';
COMMENT ON COLUMN mem0app.spark_memory_sync_audit.state IS '审计阶段或结果，如 verified、published、succeeded、failed';
COMMENT ON COLUMN mem0app.spark_memory_sync_audit.counters IS 'JSON 计数，包含新增、更新、删除和保留数量';
COMMENT ON COLUMN mem0app.spark_memory_sync_audit.error IS '失败原因，正常时可为空';
COMMENT ON COLUMN mem0app.spark_memory_sync_audit.created_at IS '本行写入时间，带时区';

COMMENT ON TABLE mem0app.spark_memory_source_ref IS '记忆证据映射。每行关联一条来源与一条记忆，支持多对多追溯和增量更新。';
COMMENT ON COLUMN mem0app.spark_memory_source_ref.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_memory_source_ref.source_id IS '主体内的来源记录 ID，对应 spark_site_docs.id，删除后可保留该编号';
COMMENT ON COLUMN mem0app.spark_memory_source_ref.memory_id IS '已发布的记忆 ID，关联索引表 id';
COMMENT ON COLUMN mem0app.spark_memory_source_ref.knowledge_level IS '知识层级，fact 事实、memory 记忆、observation 观察、profile 画像';

COMMENT ON TABLE mem0app.spark_memory_delete_task IS '索引删除补偿。按主体和记忆编号跟踪待删除对象，未完成的操作可重试。';
COMMENT ON COLUMN mem0app.spark_memory_delete_task.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_memory_delete_task.subject IS '索引主体标识，包含 UID、数据集和实例摘要，重建实例后会变化';
COMMENT ON COLUMN mem0app.spark_memory_delete_task.memory_id IS '需要移除的索引记忆 ID';
COMMENT ON COLUMN mem0app.spark_memory_delete_task.created_at IS '补偿任务创建时间';
COMMENT ON COLUMN mem0app.spark_memory_delete_task.completed_at IS '实际完成时间，空值表示待处理';

COMMENT ON TABLE mem0app.spark_mem0_site_4945b24d5de5 IS 'Mem0 向量与全文索引。每行是一条可检索的记忆。表名取自当前集合，其他部署应核对 collection_name。正文使用 BM25，向量用于相似度计算。';
COMMENT ON COLUMN mem0app.spark_mem0_site_4945b24d5de5.id IS '记忆唯一编号，与证据映射及历史表中的 memory_id 关联';
COMMENT ON COLUMN mem0app.spark_mem0_site_4945b24d5de5.subject IS '索引主体标识，包含 UID、数据集和实例摘要，重建实例后会变化';
COMMENT ON COLUMN mem0app.spark_mem0_site_4945b24d5de5.day_key IS '北京时间日期整数 YYYYMMDD，优先取 event_day，其次取 evidence_end_day';
COMMENT ON COLUMN mem0app.spark_mem0_site_4945b24d5de5.event_ms IS '事件 Unix 毫秒，缺失时写 0，用于排序和翻页';
COMMENT ON COLUMN mem0app.spark_mem0_site_4945b24d5de5.payload IS '记忆 JSON，含 data、user_id、知识层级及其他检索元数据';
COMMENT ON COLUMN mem0app.spark_mem0_site_4945b24d5de5.embedding IS '1024 维稠密向量，写入维度须与嵌入模型一致';
COMMENT ON COLUMN mem0app.spark_mem0_site_4945b24d5de5.body IS '全文检索文本，由 data 与不重复的 text_lemmatized 拼接';

COMMENT ON TABLE mem0app.spark_profile_activity IS '访问触发信号。每个主体一行，accessed 大于 consumed 时存在未消费信号。';
COMMENT ON COLUMN mem0app.spark_profile_activity.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_profile_activity.accessed IS '最近一次记录的访问时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_activity.consumed IS '已消费到的访问时间，Unix 秒，默认 0';

COMMENT ON TABLE mem0app.spark_profile_batch IS '画像初始化批次。创建批次时确定入队范围，按租户与批次号识别已建批次。';
COMMENT ON COLUMN mem0app.spark_profile_batch.tenant IS '租户标识，用于隔离不同站点的记录';
COMMENT ON COLUMN mem0app.spark_profile_batch.batch IS '策略指定的初始化批次号';
COMMENT ON COLUMN mem0app.spark_profile_batch.started IS '批次启动时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_batch.total IS '该批首次实际插入队列的用户数';

COMMENT ON TABLE mem0app.spark_profile_queue IS '用户调度队列。每个主体一行。调度器综合可执行时间、完成期限、优先级和通道预算领取任务。';
COMMENT ON COLUMN mem0app.spark_profile_queue.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_profile_queue.tenant IS '租户标识，用于隔离不同站点的记录';
COMMENT ON COLUMN mem0app.spark_profile_queue.uid IS '网站业务用户 ID，与后台登录账号 UUID 分开';
COMMENT ON COLUMN mem0app.spark_profile_queue.dataset IS '数据集，extended 为扩展集，baseline 为基线集';
COMMENT ON COLUMN mem0app.spark_profile_queue.level_no IS '调度优先级编号，5、6 用于初始化，负值可表示紧急处理';
COMMENT ON COLUMN mem0app.spark_profile_queue.source_kind IS '信号来源，如 bootstrap 表示初始化';
COMMENT ON COLUMN mem0app.spark_profile_queue.batch IS '关联初始化批次号，日常任务可为空';
COMMENT ON COLUMN mem0app.spark_profile_queue.group_no IS '初始化分组，0 近期访问助手、1 近期浏览、2 其余用户';
COMMENT ON COLUMN mem0app.spark_profile_queue.first_seen IS '合并窗口内最早信号时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_queue.last_seen IS '最新信号时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_queue.due IS '计划完成期限，Unix 秒，可为空';
COMMENT ON COLUMN mem0app.spark_profile_queue.ready IS '合并等待结束后最早可执行时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_queue.retry_at IS '失败后下次可尝试时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_queue.failures IS '累计失败次数，决定退避延时';
COMMENT ON COLUMN mem0app.spark_profile_queue.state IS '排队或执行状态，如 queued、running';
COMMENT ON COLUMN mem0app.spark_profile_queue.signal_key IS '触发信号的标识，用于区分来源变化';
COMMENT ON COLUMN mem0app.spark_profile_queue.activity IS '初始化排序用的最近活跃时间，取访问、浏览、登录时间最大值，Unix 秒';

COMMENT ON TABLE mem0app.spark_profile_execution IS '调度执行记录。每次执行保留独立记录。定时器记录可以没有用户，用户任务按版本关联同步任务。';
COMMENT ON COLUMN mem0app.spark_profile_execution.id IS '自增执行编号';
COMMENT ON COLUMN mem0app.spark_profile_execution.tenant IS '租户标识，用于隔离不同站点的记录';
COMMENT ON COLUMN mem0app.spark_profile_execution.owner_id IS '用户存储键，由租户和数据集的命名空间摘要、冒号及业务 UID 组成';
COMMENT ON COLUMN mem0app.spark_profile_execution.uid IS '网站业务用户 ID，与后台登录账号 UUID 分开';
COMMENT ON COLUMN mem0app.spark_profile_execution.dataset IS '数据集，extended 为扩展集，baseline 为基线集';
COMMENT ON COLUMN mem0app.spark_profile_execution.batch IS '所属初始化批次编号';
COMMENT ON COLUMN mem0app.spark_profile_execution.lane IS '调度通道，如 normal 或 initialization';
COMMENT ON COLUMN mem0app.spark_profile_execution.level_no IS '执行时的调度优先级编号';
COMMENT ON COLUMN mem0app.spark_profile_execution.source_kind IS '触发本次执行的信号或定时任务类型';
COMMENT ON COLUMN mem0app.spark_profile_execution.mode IS '本次使用的处理模式，取自日常或初始化策略';
COMMENT ON COLUMN mem0app.spark_profile_execution.state IS '执行状态，如 running、succeeded、error、interrupted';
COMMENT ON COLUMN mem0app.spark_profile_execution.first_seen IS '首次接收信号时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_execution.due IS '计划完成期限，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_execution.started IS '执行开始时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_execution.finished IS '执行结束时间，Unix 秒，执行中可为空';
COMMENT ON COLUMN mem0app.spark_profile_execution.version IS '关联的同步版本摘要';
COMMENT ON COLUMN mem0app.spark_profile_execution.attempt IS '本次为第几次尝试';
COMMENT ON COLUMN mem0app.spark_profile_execution.calls IS '本次执行已预留的模型调用次数';
COMMENT ON COLUMN mem0app.spark_profile_execution.error IS '执行异常摘要';
COMMENT ON COLUMN mem0app.spark_profile_execution.details IS '执行结果或诊断信息，按任务类型解析';

COMMENT ON TABLE mem0app.spark_profile_call IS '模型调用额度流水。每次预留模型调用额度写入一行。该表没有主键，只记录调用计量信息。';
COMMENT ON COLUMN mem0app.spark_profile_call.tenant IS '租户标识，用于隔离不同站点的记录';
COMMENT ON COLUMN mem0app.spark_profile_call.execution_id IS '逻辑关联 spark_profile_execution.id';
COMMENT ON COLUMN mem0app.spark_profile_call.started IS '预留调用额度的时间，Unix 秒';

COMMENT ON TABLE mem0app.spark_profile_policy_revision IS '调度策略版本。每次发布追加新版本，恢复旧配置也生成新版本，版本 0 保存初始文件配置。';
COMMENT ON COLUMN mem0app.spark_profile_policy_revision.tenant IS '租户标识，用于隔离不同站点的记录';
COMMENT ON COLUMN mem0app.spark_profile_policy_revision.revision IS '租户内策略版本号';
COMMENT ON COLUMN mem0app.spark_profile_policy_revision.config_text IS '该版本的完整策略 JSON 文本';
COMMENT ON COLUMN mem0app.spark_profile_policy_revision.actor IS '提交配置的管理员或调用身份';
COMMENT ON COLUMN mem0app.spark_profile_policy_revision.saved_at IS '版本保存时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_policy_revision.restored_from IS '恢复时所用的历史版本号，普通发布为空';

COMMENT ON TABLE mem0app.spark_profile_policy_runtime IS '调度策略运行状态。每租户一行，由 Worker 回报最近检查结果。';
COMMENT ON COLUMN mem0app.spark_profile_policy_runtime.tenant IS '租户标识，用于隔离不同站点的记录';
COMMENT ON COLUMN mem0app.spark_profile_policy_runtime.revision IS '当前加载的策略版本号';
COMMENT ON COLUMN mem0app.spark_profile_policy_runtime.config_text IS '实际生效策略的 JSON 文本';
COMMENT ON COLUMN mem0app.spark_profile_policy_runtime.checked_at IS '上次检查时间，Unix 秒';
COMMENT ON COLUMN mem0app.spark_profile_policy_runtime.error IS '加载或校验异常';
COMMENT ON COLUMN mem0app.spark_profile_policy_runtime.overrides IS '环境配置覆盖项的 JSON 文本';

COMMENT ON TABLE mem0app.spark_admin_request_logs IS 'HTTP 请求日志。一条 HTTP 请求对应一个 UUID。使用左连接读取上下文，保留缺少主体或历史扩展信息的记录。';
COMMENT ON COLUMN mem0app.spark_admin_request_logs.id IS '请求日志 UUID，连接两张扩展表的 request_id';
COMMENT ON COLUMN mem0app.spark_admin_request_logs.method IS 'HTTP 方法，如 GET、POST、PUT、DELETE';
COMMENT ON COLUMN mem0app.spark_admin_request_logs.path IS '接口路径，不含查询字符串';
COMMENT ON COLUMN mem0app.spark_admin_request_logs.status_code IS 'HTTP 响应码，控制台以 2xx 统计成功';
COMMENT ON COLUMN mem0app.spark_admin_request_logs.latency_ms IS '服务端测得的请求耗时，单位毫秒';
COMMENT ON COLUMN mem0app.spark_admin_request_logs.auth_type IS '认证方式，如 bearer、api_key、admin_api_key、none';
COMMENT ON COLUMN mem0app.spark_admin_request_logs.created_at IS '本行写入时间，带时区';

COMMENT ON TABLE mem0app.spark_site_request_context IS '请求业务上下文。补充 HTTP 请求与业务主体、同步版本的关系。与 spark_admin_request_logs 同事务写入，二者由应用关联。';
COMMENT ON COLUMN mem0app.spark_site_request_context.request_id IS '对应 spark_admin_request_logs.id 的 UUID';
COMMENT ON COLUMN mem0app.spark_site_request_context.trace_id IS '返回给调用方的 X-Request-ID，用于跨日志查询';
COMMENT ON COLUMN mem0app.spark_site_request_context.subject IS '索引主体标识，包含 UID、数据集和实例摘要，重建实例后会变化';
COMMENT ON COLUMN mem0app.spark_site_request_context.business_user_id IS '从有效主体中提取的业务 UID，归属未知时为空';
COMMENT ON COLUMN mem0app.spark_site_request_context.dataset IS '数据集，extended 为扩展集，baseline 为基线集';
COMMENT ON COLUMN mem0app.spark_site_request_context.request_type IS '按任务标记、请求方法与路径判定的同步、查询、写入、更新或删除';
COMMENT ON COLUMN mem0app.spark_site_request_context.task_id IS '同步版本标识，来自校验后的 X-Site-Task，可关联同一任务的多次请求';
COMMENT ON COLUMN mem0app.spark_site_request_context.created_at IS '本行写入时间，带时区';

COMMENT ON TABLE mem0app.spark_site_request_payload IS '请求和响应正文预览。按租户和请求号读取。仅适用于采集范围内的 HTTP 请求，不记录 Agent 内部执行过程。历史请求可能没有对应行。';
COMMENT ON COLUMN mem0app.spark_site_request_payload.request_id IS '外键引用 spark_site_request_context.request_id，删除上下文时级联删除预览';
COMMENT ON COLUMN mem0app.spark_site_request_payload.tenant IS '租户标识，用于隔离不同站点的记录';
COMMENT ON COLUMN mem0app.spark_site_request_payload.request_input IS '脱敏后的查询参数及 JSON 请求体预览，重复参数保留为数组';
COMMENT ON COLUMN mem0app.spark_site_request_payload.response_output IS '脱敏后的 JSON 响应预览，超限、非 JSON 或空响应显示相应提示';

COMMENT ON TABLE mem0app.spark_admin_users IS '后台登录账号。每个后台账号一行。唯一索引限制重复邮箱，并限制 admin 角色最多一行。';
COMMENT ON COLUMN mem0app.spark_admin_users.id IS '后台账号 UUID';
COMMENT ON COLUMN mem0app.spark_admin_users.name IS '账号显示名';
COMMENT ON COLUMN mem0app.spark_admin_users.email IS '登录邮箱，唯一索引约束';
COMMENT ON COLUMN mem0app.spark_admin_users.password_hash IS '密码哈希，不保存明文密码';
COMMENT ON COLUMN mem0app.spark_admin_users.role IS '后台权限角色，例如 admin';
COMMENT ON COLUMN mem0app.spark_admin_users.created_at IS '账号创建时间';
COMMENT ON COLUMN mem0app.spark_admin_users.last_login_at IS '最近一次登录时间，尚无登录时可为空';

COMMENT ON TABLE mem0app.spark_admin_api_keys IS 'API 密钥登记。每把后台签发的密钥一行，凭证归属通过 created_by 关联后台账号。';
COMMENT ON COLUMN mem0app.spark_admin_api_keys.id IS '密钥记录 UUID';
COMMENT ON COLUMN mem0app.spark_admin_api_keys.key_prefix IS '密钥前缀，用于识别和缩小匹配范围';
COMMENT ON COLUMN mem0app.spark_admin_api_keys.key_hash IS '用于验证提交密钥的哈希值';
COMMENT ON COLUMN mem0app.spark_admin_api_keys.label IS '管理界面显示的密钥名称';
COMMENT ON COLUMN mem0app.spark_admin_api_keys.created_by IS '签发账号 UUID，引用 spark_admin_users.id，账号删除时级联清理';
COMMENT ON COLUMN mem0app.spark_admin_api_keys.last_used_at IS '最近一次使用时间';
COMMENT ON COLUMN mem0app.spark_admin_api_keys.revoked_at IS '撤销时间，未撤销为空';
COMMENT ON COLUMN mem0app.spark_admin_api_keys.created_at IS '签发时间';

COMMENT ON TABLE mem0app.spark_admin_refresh_token_jtis IS '刷新令牌登记。按令牌唯一编号跟踪使用状态。删除用户时由外键级联清理。';
COMMENT ON COLUMN mem0app.spark_admin_refresh_token_jtis.jti IS '刷新令牌的唯一标识，不保存完整令牌';
COMMENT ON COLUMN mem0app.spark_admin_refresh_token_jtis.user_id IS '所属后台账号 UUID，引用 spark_admin_users.id';
COMMENT ON COLUMN mem0app.spark_admin_refresh_token_jtis.expires_at IS '令牌过期时间';
COMMENT ON COLUMN mem0app.spark_admin_refresh_token_jtis.used_at IS '该令牌被使用的时间，未使用为空';
COMMENT ON COLUMN mem0app.spark_admin_refresh_token_jtis.created_at IS '令牌登记时间';

COMMENT ON TABLE mem0app.spark_admin_settings IS '服务全局配置。以配置键保存服务级设置。与按主体隔离的 spark_site_settings 分开管理。';
COMMENT ON COLUMN mem0app.spark_admin_settings.key IS '配置项名称';
COMMENT ON COLUMN mem0app.spark_admin_settings.value IS '序列化的设置内容，可能含敏感配置';
COMMENT ON COLUMN mem0app.spark_admin_settings.updated_at IS '最后更新时间';

COMMENT ON TABLE mem0app.spark_memory_history IS '记忆变更历史。记录 SDK 写入的单次记忆变化，按创建时间、更新时间和序号排序。';
COMMENT ON COLUMN mem0app.spark_memory_history.id IS '历史事件 ID';
COMMENT ON COLUMN mem0app.spark_memory_history.memory_id IS '对应记忆的 ID，一条记忆可有多个事件';
COMMENT ON COLUMN mem0app.spark_memory_history.old_memory IS '变化前的记忆文本，新增时可为空';
COMMENT ON COLUMN mem0app.spark_memory_history.new_memory IS '变化后的记忆文本，删除时可为空';
COMMENT ON COLUMN mem0app.spark_memory_history.event IS 'SDK 事件类型，如 ADD、UPDATE、DELETE';
COMMENT ON COLUMN mem0app.spark_memory_history.created_at IS 'SDK 记录的创建时间文本';
COMMENT ON COLUMN mem0app.spark_memory_history.updated_at IS 'SDK 记录的更新时间文本';
COMMENT ON COLUMN mem0app.spark_memory_history.is_deleted IS '删除标记，1 表示已删除，0 表示未删除';
COMMENT ON COLUMN mem0app.spark_memory_history.actor_id IS '执行者标识，由 SDK 提供';
COMMENT ON COLUMN mem0app.spark_memory_history.role IS '执行者或消息的角色信息';
COMMENT ON COLUMN mem0app.spark_memory_history.ordinal IS '自增插入顺序，在时间相同时确定先后';

COMMENT ON TABLE mem0app.spark_memory_messages IS 'SDK 短期上下文。按 session_scope 分隔，当前写入实现每个范围仅保留最近 10 条。请求日志单独存储。';
COMMENT ON COLUMN mem0app.spark_memory_messages.id IS '消息 ID';
COMMENT ON COLUMN mem0app.spark_memory_messages.session_scope IS 'SDK 会话隔离键，同一范围内按序号取最近消息';
COMMENT ON COLUMN mem0app.spark_memory_messages.role IS '发送方角色';
COMMENT ON COLUMN mem0app.spark_memory_messages.content IS '消息文本';
COMMENT ON COLUMN mem0app.spark_memory_messages.name IS '可选的发送方名称';
COMMENT ON COLUMN mem0app.spark_memory_messages.created_at IS '消息创建时间文本';
COMMENT ON COLUMN mem0app.spark_memory_messages.ordinal IS '自增写入顺序，用于截取最近 10 条';

COMMENT ON TABLE mem0app.spark_legacy_history IS '旧记忆历史归档。保留原历史字段，增加 scope 以区分旧库中相同的事件 ID。';
COMMENT ON COLUMN mem0app.spark_legacy_history.scope IS '迁移来源 SQLite 文件名去掉扩展名后的标识';
COMMENT ON COLUMN mem0app.spark_legacy_history.id IS '历史事件 ID';
COMMENT ON COLUMN mem0app.spark_legacy_history.memory_id IS '对应记忆的 ID，一条记忆可有多个事件';
COMMENT ON COLUMN mem0app.spark_legacy_history.old_memory IS '变化前的记忆文本，新增时可为空';
COMMENT ON COLUMN mem0app.spark_legacy_history.new_memory IS '变化后的记忆文本，删除时可为空';
COMMENT ON COLUMN mem0app.spark_legacy_history.event IS 'SDK 事件类型，如 ADD、UPDATE、DELETE';
COMMENT ON COLUMN mem0app.spark_legacy_history.created_at IS 'SDK 记录的创建时间文本';
COMMENT ON COLUMN mem0app.spark_legacy_history.updated_at IS 'SDK 记录的更新时间文本';
COMMENT ON COLUMN mem0app.spark_legacy_history.is_deleted IS '删除标记，1 表示已删除，0 表示未删除';
COMMENT ON COLUMN mem0app.spark_legacy_history.actor_id IS '执行者标识，由 SDK 提供';
COMMENT ON COLUMN mem0app.spark_legacy_history.role IS '执行者或消息的角色信息';
COMMENT ON COLUMN mem0app.spark_legacy_history.ordinal IS '旧库导入时的行顺序';

COMMENT ON TABLE mem0app.spark_legacy_messages IS '旧消息归档。按旧库范围和原消息 ID 保存归档。不会作为请求日志输入或输出。';
COMMENT ON COLUMN mem0app.spark_legacy_messages.scope IS '迁移来源 SQLite 文件名去掉扩展名后的标识';
COMMENT ON COLUMN mem0app.spark_legacy_messages.id IS '消息 ID';
COMMENT ON COLUMN mem0app.spark_legacy_messages.session_scope IS 'SDK 会话隔离键，同一范围内按序号取最近消息';
COMMENT ON COLUMN mem0app.spark_legacy_messages.role IS '发送方角色';
COMMENT ON COLUMN mem0app.spark_legacy_messages.content IS '消息文本';
COMMENT ON COLUMN mem0app.spark_legacy_messages.name IS '可选的发送方名称';
COMMENT ON COLUMN mem0app.spark_legacy_messages.created_at IS '消息创建时间文本';
COMMENT ON COLUMN mem0app.spark_legacy_messages.ordinal IS '旧库导入时的行顺序';

RESET search_path;
