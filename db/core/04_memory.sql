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
