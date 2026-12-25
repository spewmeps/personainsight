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
