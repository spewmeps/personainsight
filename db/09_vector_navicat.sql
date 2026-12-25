-- PersonaInsight / text-embedding-v4 / 1024 维。请在与 01 至 08 相同的应用模式下整份执行。
BEGIN;
CREATE TABLE spark_persona_core_memory_vector_4945b24d5de5 (
    id varchar(128) PRIMARY KEY, subject text, day_key integer,
    event_ms bigint NOT NULL, payload jsonb NOT NULL,
    embedding vector(1024) NOT NULL, body text NOT NULL
) WITH (storage_type=astore);
CREATE INDEX spark_persona_core_memory_vector_4945b24d5de5_scope ON spark_persona_core_memory_vector_4945b24d5de5(subject,day_key);
CREATE INDEX spark_persona_core_memory_vector_4945b24d5de5_bm ON spark_persona_core_memory_vector_4945b24d5de5 USING bm25(body);
COMMIT;
