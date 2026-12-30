"""Exercise both DB-API drivers against an isolated schema without model calls."""

import os
from contextlib import closing
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from personainsight.repositories import database, demo_data, local
from personainsight.services import overview
from sqlalchemy.pool import QueuePool


@skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
class DemoDataTests(TestCase):
    def setUp(self):
        schema = "demo_test_" + uuid4().hex
        admin = self.enterContext(closing(database.connect()))
        admin.autocommit = True
        self.cur = self.enterContext(admin.cursor())
        self.cur.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(self.cur.execute, f"DROP SCHEMA {schema} CASCADE")
        self.cur.execute(f"SET search_path TO {schema}")

        def connect():
            conn = database.connect()
            with conn.cursor() as cur:
                cur.execute(f"SET search_path TO {schema}")
            conn.commit()
            return conn

        pool = QueuePool(connect)
        self.addCleanup(pool.dispose)
        self.enterContext(patch.object(database, "pool", return_value=pool))
        self.enterContext(patch.object(local, "connect", connect))
        self.enterContext(patch.dict(local.ACCOUNTS, zhang="100001", yi="100002"))
        self.messages = []
        self.report = self.messages.append
        self.scope = schema
        self.owner = database.owner_id(schema, "100001")

    def seed(self, user="zhang", report=None, restore=False):
        store = local.LocalStore(
            self.scope,
            user,
            extended=True,
            progress=report or self.report,
            restore_demo=restore,
        )
        store.db.close()

    def remove(self, confirm=True):
        return demo_data.remove(self.owner, "100001", True, confirm, self.report)

    def count(self, uid="100001"):
        self.cur.execute(
            "SELECT count(*) FROM spark_persona_core_source_record WHERE owner_id=%s",
            (database.owner_id(self.scope, uid),),
        )
        return self.cur.fetchone()[0]

    def test_retrieval_counts_by_tenant_and_day(self):
        from datetime import datetime, timedelta
        from types import SimpleNamespace

        from personainsight.engine.retrieval.memories import record_retrieval

        database.ensure_demo_tables(self.report)
        self.cur.execute("DROP TABLE spark_persona_core_memory_retrieval_daily")
        database.initialize()
        site = SimpleNamespace(tenant=self.scope, execute=self.cur.execute)
        record_retrieval(site)
        record_retrieval(site)
        yesterday = datetime.now(overview.TZ).date() - timedelta(days=1)
        self.cur.execute(
            """INSERT INTO spark_persona_core_memory_retrieval_daily VALUES
               (%s,%s,3),('other',%s,10)""",
            (self.scope, yesterday, yesterday),
        )
        totals = overview.user_totals(self.scope)
        self.assertEqual(totals["retrievals"], {"total": 5, "today": 2})

    def test_setup_rollback_and_scoped_cleanup(self):
        self.assertEqual(self.remove(), 0)
        database.ensure_demo_tables(self.report)
        self.assertIn("补建 29 张", self.messages[-1])
        self.assertNotIn("audit_request", " ".join(self.messages))
        self.cur.execute("DROP TABLE spark_persona_core_auth_api_key")
        database.ensure_demo_tables(self.report)
        self.assertIn("补建 1 张", self.messages[-1])

        def interrupt(line):
            if "进度 100/" in line:
                raise ValueError("cancel")

        with self.assertRaisesRegex(ValueError, "cancel"):
            self.seed(report=interrupt)
        self.assertEqual(self.count(), 0)
        self.seed()
        count = self.count()
        self.assertGreater(count, 100)
        self.assertTrue(any(f"{count}/{count}" in msg for msg in self.messages))
        self.seed()
        self.assertEqual(self.count(), count)
        self.seed("yi")
        other = self.count("100002")
        self.assertGreater(other, 0)
        self.assertEqual(self.remove(False), count)
        self.assertEqual(self.count(), count)
        self.cur.execute(
            "UPDATE spark_persona_core_source_record SET body='{}' WHERE owner_id=%s AND id='profile:P01:v1'",
            (self.owner,),
        )
        self.cur.execute(
            "INSERT INTO spark_persona_core_source_record(owner_id,id,body) VALUES(%s,'custom','{}')",
            (self.owner,),
        )
        self.assertEqual(self.remove(), count - 1)
        self.assertEqual(self.count(), 2)
        self.assertEqual(self.count("100002"), other)
        self.assertEqual(self.remove(), 0)
        self.seed()
        self.assertEqual(self.count(), 2)
        self.seed(restore=True)
        self.assertEqual(self.count(), count + 1)
        self.assertEqual(self.remove(), count - 1)

    def test_api_start_upgrades_only_v4_and_preserves_data(self):
        database.ensure_demo_tables(self.report)
        self.cur.execute("DROP TABLE spark_persona_core_source_overview")
        self.cur.execute(
            "DELETE FROM spark_persona_core_schema_version WHERE version=5"
        )
        self.cur.execute(
            "INSERT INTO spark_persona_core_source_revision(owner_id,revision) VALUES('existing',42)"
        )
        with self.assertRaisesRegex(RuntimeError, "应用表版本 4"):
            database.ensure_demo_tables(self.report)
        database.ensure_demo_tables(self.report, upgrade_v4=True)
        database.ensure_demo_tables(self.report, upgrade_v4=True)
        self.assertEqual(self.messages.count("应用表已升级到版本 5"), 1)
        self.cur.execute("SELECT count(*) FROM spark_persona_core_source_overview")
        self.assertEqual(self.cur.fetchone()[0], 0)
        self.cur.execute(
            "SELECT revision FROM spark_persona_core_source_revision WHERE owner_id='existing'"
        )
        self.assertEqual(self.cur.fetchone()[0], 42)
        self.cur.execute(
            "SELECT version FROM spark_persona_core_schema_version ORDER BY version"
        )
        self.assertEqual([r[0] for r in self.cur], [1, 2, 3, 4, 5])
        self.cur.execute(
            "INSERT INTO spark_persona_core_schema_version(version) VALUES(6)"
        )
        with self.assertRaisesRegex(RuntimeError, "应用表版本 6"):
            database.ensure_demo_tables(self.report, upgrade_v4=True)

    def test_api_start_rolls_back_failed_upgrade(self):
        database.ensure_demo_tables(self.report)
        self.cur.execute("DROP TABLE spark_persona_core_source_overview")
        self.cur.execute(
            "DELETE FROM spark_persona_core_schema_version WHERE version=5"
        )
        self.cur.execute(
            "ALTER TABLE spark_persona_core_schema_version ADD CONSTRAINT reject_v5 CHECK (version < 5)"
        )
        with self.assertRaises(database.driver().DatabaseError):
            database.ensure_demo_tables(self.report, upgrade_v4=True)
        self.cur.execute("SELECT max(version) FROM spark_persona_core_schema_version")
        self.assertEqual(self.cur.fetchone()[0], 4)
        self.cur.execute(
            "SELECT 1 FROM pg_tables WHERE schemaname=current_schema() AND tablename='spark_persona_core_source_overview'"
        )
        self.assertIsNone(self.cur.fetchone())

    def test_legacy_and_spark_guard(self):
        database.ensure_demo_tables(self.report)
        self.seed()
        self.cur.execute(
            "DELETE FROM spark_persona_core_sync_user_state WHERE owner_id=%s AND key='demo_seed'",
            (self.owner,),
        )
        self.assertEqual(self.remove(False), self.count())
        self.cur.execute(
            "INSERT INTO spark_persona_core_sync_user_state VALUES(%s,'spark_articles','{}')",
            (self.owner,),
        )
        with self.assertRaisesRegex(ValueError, "拒绝删除"):
            self.remove()

    @patch.object(overview, "PAGE_SIZE", 1)
    @patch.dict(os.environ, DEMO_AS_OF="")
    def test_persistent_overview(self):
        database.ensure_demo_tables(self.report)
        self.cur.execute("DROP TABLE spark_persona_core_source_overview")
        self.cur.execute(
            "DELETE FROM spark_persona_core_schema_version WHERE version=5"
        )
        database.initialize()
        prefix = overview.digest([self.scope, "extended", None]) + ":"
        for suffix in ("1", "2", "3"):
            self.cur.execute(
                "INSERT INTO spark_persona_core_source_revision(owner_id) VALUES(%s)",
                (prefix + suffix,),
            )
            self.cur.execute(
                """INSERT INTO spark_persona_core_sync_user_state VALUES
                (%s,'instance','"abc"'),(%s,'spark_keys','[]')""",
                (prefix + suffix, prefix + suffix),
            )
        self.cur.execute(
            """INSERT INTO spark_persona_core_source_record(owner_id,id,body) VALUES
            (%s,'bad','{'),(%s,'profile:P01:v1','{"name":"Alice"}'),
            (%s,'search','{"activity_type":"搜索","occurred_at":"2024-01-01T09:00:00+08:00"}')""",
            (prefix + "1", prefix + "3", prefix + "3"),
        )

        def read():
            entries, _, missing, invalid = overview.overview_entries(self.scope, None)
            return {row["uid"]: row for row, _ in entries}, missing, invalid

        self.assertEqual(read(), ({}, 3, 0))
        with self.assertLogs(overview.logger, level="WARNING"):
            overview.refresh_batch(self.scope)
        rows, missing, invalid = read()
        self.assertEqual((missing, invalid), (0, 1))
        self.assertIsNone(rows["2"]["name"])
        self.assertEqual(rows["3"]["name"], "Alice")
        self.assertEqual(rows["3"]["last_active"].year, 2024)
        self.cur.execute(
            """UPDATE spark_persona_core_source_overview SET version_day='2000-01-01'
            WHERE owner_id=%s""",
            (prefix + "3",),
        )
        with patch.object(
            overview, "_documents", side_effect=AssertionError("unexpected scan")
        ):
            overview.refresh_batch(self.scope)
            self.assertEqual(read()[0], rows)
        self.cur.execute(
            """INSERT INTO spark_persona_core_sync_user_state VALUES (%s,'blocked','["Alice"]')""",
            (prefix + "3",),
        )
        self.cur.execute(
            "UPDATE spark_persona_core_source_revision SET revision=revision+1 WHERE owner_id=%s",
            (prefix + "3",),
        )
        self.assertNotIn("3", read()[0])
        overview.refresh_batch(self.scope)
        self.assertIsNone(read()[0]["3"]["name"])
