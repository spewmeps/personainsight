-- PersonaInsight 首次安装。仅用于空的应用模式，使用 gsql -f db/init.sql。
-- 使用 .env.example 默认的 text-embedding-v4 / 1024。其他模型请使用 make init-db。
-- 来源表由 DBA 单独执行 db/external/spark.sql；本机启动脚本自动准备。
\set ON_ERROR_STOP on
\set collection spark_persona_core_memory_vector_4945b24d5de5
\set dimensions 1024
\set scope_index spark_persona_core_memory_vector_4945b24d5de5_scope
\set bm_index spark_persona_core_memory_vector_4945b24d5de5_bm
BEGIN;
SELECT pg_advisory_xact_lock(2026, 1);
DO $$
BEGIN
    IF current_schema() IS NULL OR EXISTS (SELECT 1 FROM pg_tables WHERE schemaname=current_schema()) THEN
        RAISE EXCEPTION 'PersonaInsight requires an empty application schema';
    END IF;
END $$;
\ir core/01_system.sql
INSERT INTO spark_persona_core_schema_version(version) VALUES (1), (2), (3), (4), (5);
\ir console/01_auth.sql
\ir core/02_source.sql
\ir core/03_sync.sql
\ir core/04_memory.sql
\ir core/05_profile.sql
\ir core/06_schedule.sql
\ir core/07_auth.sql
\ir core/08_mcp.sql
\ir core/09_vector.sql
COMMIT;
