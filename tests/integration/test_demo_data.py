"""Exercise both DB-API drivers against an isolated schema without model calls."""

import os
from contextlib import closing
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from personainsight.repositories import database, demo_data, local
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

    def test_setup_rollback_and_scoped_cleanup(self):
        self.assertEqual(self.remove(), 0)
        database.ensure_demo_tables(self.report)
        self.assertIn("补建 27 张", self.messages[-1])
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
