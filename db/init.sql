-- PersonaInsight 首次安装。仅用于空的应用模式，使用 gsql -f db/init.sql。
-- 使用 .env.example 默认的 text-embedding-v4 / 1024。其他模型请使用 make init-db。
-- 来源表由 DBA 单独执行 db/spark.sql；本机启动脚本自动准备。
\set ON_ERROR_STOP on
\set collection spark_mem0_site_4945b24d5de5
\set dimensions 1024
\set scope_index spark_mem0_site_4945b24d5de5_scope
\set bm_index spark_mem0_site_4945b24d5de5_bm
BEGIN;
SELECT pg_advisory_xact_lock(2026, 1);
DO $$
BEGIN
    IF current_schema() IS NULL OR EXISTS (SELECT 1 FROM pg_tables WHERE schemaname=current_schema()) THEN
        RAISE EXCEPTION 'PersonaInsight requires an empty application schema';
    END IF;
END $$;
\ir init/version.sql
INSERT INTO spark_persona_migrations(version) VALUES (1), (2), (3);
\ir init/schema.sql
\ir init/memory_compute_state.sql
\ir init/profile_schedule.sql
\ir init/leases.sql
\ir init/admin.sql
\ir init/vector.sql
COMMIT;
