"""Exercise a populated v3 schema without modifying the configured application tables."""

import os
from unittest import TestCase, skipUnless
from uuid import uuid4

from personainsight.repositories.database import initialize, transaction
from personainsight.repositories.db_driver import sql_module


@skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
class SchemaUpgradeTests(TestCase):
    def test_upgrade_preserves_data_and_reuses_indexes(self):
        sql = sql_module()
        schema = sql.Identifier("test_persona_" + uuid4().hex)
        with transaction() as cur:
            cur.execute("SAVEPOINT schema_test")
            try:
                cur.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
                cur.execute(sql.SQL("SET LOCAL search_path TO {}").format(schema))
                cur.execute("""
                    CREATE TABLE spark_persona_migrations (version int PRIMARY KEY);
                    INSERT INTO spark_persona_migrations VALUES (3);
                    CREATE TABLE spark_profile_activity (
                        owner_id text PRIMARY KEY, accessed double precision NOT NULL,
                        consumed double precision NOT NULL DEFAULT 0
                    );
                    CREATE INDEX profile_dirty_agent ON spark_profile_activity(accessed)
                        WHERE accessed > consumed;
                    INSERT INTO spark_profile_activity VALUES ('test', 5, 2);
                """)
                cur.execute("SELECT 'profile_dirty_agent'::regclass::oid")
                index_oid = cur.fetchone()[0]
                initialize()
                initialize()
                cur.execute(
                    "SELECT owner_id,accessed_at,consumed_at FROM spark_persona_core_profile_user_activity"
                )
                self.assertEqual(cur.fetchall(), [("test", 5, 2)])
                cur.execute(
                    "SELECT 'spark_persona_core_profile_user_activity_dirty_idx'::regclass::oid"
                )
                self.assertEqual(cur.fetchone()[0], index_oid)
                cur.execute(
                    "SELECT count(*) FROM pg_indexes WHERE schemaname=current_schema() AND indexname='spark_persona_core_schedule_execution_timer_idx'"
                )
                self.assertEqual(cur.fetchone()[0], 1)
            finally:
                cur.execute("ROLLBACK TO schema_test")
