"""Exercise real Spark reads and version acknowledgements in an isolated schema."""

import os
from contextlib import closing
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from personainsight.cli import spark_sync
from personainsight.repositories import database, local
from personainsight.services.site import Site
from personainsight.workers import backlog, policy, spark
from personainsight.workers.diagnostics import Issues
from sqlalchemy.pool import QueuePool


@skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
class SparkErrors(TestCase):
    def setUp(self):
        schema = "sp_test_" + uuid4().hex
        admin = self.enterContext(closing(database.connect()))
        admin.autocommit = True
        cur = self.enterContext(admin.cursor())
        cur.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(cur.execute, f"DROP SCHEMA {schema} CASCADE")

        def connect():
            db = database.connect()
            with db.cursor() as c:
                c.execute(f"SET search_path TO {schema}")
            db.commit()
            return db

        pool = QueuePool(connect)
        self.addCleanup(pool.dispose)
        self.enterContext(patch.object(database, "pool", return_value=pool))
        self.enterContext(patch.object(local, "connect", connect))
        self.enterContext(
            patch.dict(
                os.environ,
                MEM0_TENANT=schema,
                MEM0_SOURCE_TENANT=schema,
                EMBEDDING_MODEL="test",
                MEM0_SERVER_URL="",
            )
        )
        self.enterContext(patch.multiple(spark, PROFILE="portrait", FEED="feed"))
        self.tenant = schema
        database.initialize()
        with database.transaction() as c:
            c.execute(
                """CREATE TABLE portrait(uid bigint primary key,w3id text,name text,portrait_data jsonb,last_login_time varchar(255),update_time text,del_flag int default 0,is_flash int default 0)"""
            )
            c.execute(
                """CREATE TABLE feed(id bigint primary key,uid bigint,type int,uni_entity_id text,entity_context text,update_time text,del_flag int default 0,is_flash int default 0)"""
            )
            c.execute(
                """INSERT INTO portrait(uid,portrait_data,update_time) VALUES (41,'[]','2025-01-01')"""
            )
            c.execute("""INSERT INTO feed(id,uid,type,entity_context,update_time) VALUES
                (1,41,5,'ok','2025-01-01'),(2,41,5,'','2025-01-02'),
                (3,41,5,'private body','invalid'),(4,41,5,'ok','2025-01-04')""")

    def test_bounded_raw_round_before_model_window(self):
        from time import time

        from personainsight.workers import source_batches
        from personainsight.workers.dispatch import Dispatcher

        p = policy.file_policy()
        p.daily.source_workers = p.daily.users_per_worker = 1
        p.daily.mode = "custom"
        p.daily.custom = []
        d = Dispatcher(self.tenant, p, None)
        self.addCleanup(d.pool.shutdown)
        now = time()
        with database.transaction() as c:
            c.execute("DELETE FROM feed")
            c.execute("UPDATE portrait SET name='用户',portrait_data='{}'")
            c.execute(
                "INSERT INTO portrait(uid,name,portrait_data,update_time) VALUES(42,'用户','{}','2025-01-01')"
            )
            backlog.enqueue(
                c,
                self.tenant,
                p,
                [
                    (
                        backlog.prefix(self.tenant, "extended") + uid,
                        "extended",
                        3,
                        "spark",
                        now,
                        now,
                        uid,
                    )
                    for uid in ("41", "42")
                ],
                now,
            )
            self.assertFalse(d.claim(c, now))
        self.assertEqual(len(source_batches.candidates(self.tenant, p)), 1)
        source_batches.run(self.tenant, p, lambda: False)
        with database.transaction() as c:
            c.execute(
                "SELECT user_id,state,error_message FROM spark_persona_core_schedule_execution WHERE source_kind='source_sync'"
            )
            self.assertEqual(c.fetchall(), [("41", "succeeded", None)])
            self.assertFalse(d.claim(c, now))
            c.execute("SELECT is_flash FROM portrait WHERE uid=41")
            self.assertEqual(c.fetchone()[0], 0)
            p.daily.mode = "balanced"
            (job,) = d.claim(c, now)
            self.assertEqual(job.uid, "41")
            self.assertEqual(source_batches.candidates(self.tenant, p)[0][1], "42")

    def test_w3id_force_reloads_acknowledged_rows_and_reports_publication(self):
        from types import SimpleNamespace

        from personainsight.api.site_data import sources
        from personainsight.engine.knowledge import metadata
        from personainsight.services.site import Engine

        with database.transaction() as c:
            c.execute("DELETE FROM feed WHERE id IN (2,3)")
            c.execute("""UPDATE feed SET type=6, is_flash=1, entity_context='工程实践',
                      update_time=current_timestamp::text""")
            c.execute("""UPDATE portrait SET name='测试',w3id='A001',is_flash=1,
                        portrait_data='{"关注的学术领域":["推荐系统"]}'""")
        rows = []

        def reconcile(claims, **kwargs):
            mapping = {str(i): claim for i, claim in enumerate(claims)}
            rows[:] = [
                {"id": mid, "memory": claim["text"], "metadata": metadata(claim)}
                for mid, claim in mapping.items()
            ]
            return mapping

        self.enterContext(patch.object(Engine, "reconcile", side_effect=reconcile))
        self.enterContext(patch.object(Engine, "rows", return_value=rows))
        generate = self.enterContext(
            patch(
                "personainsight.services.site.generate",
                side_effect=[
                    {
                        "preferences": {"text": "关注工程实践", "refs": [1, 2]},
                        "memories": [],
                    },
                    {"preferences": {"text": "重视工程实践", "refs": [1]}},
                ]
                * 2,
            )
        )

        def run(force):
            messages = []
            self.assertEqual(
                spark_sync.run("", force, messages.append, False, w3ids=["A001"]),
                0,
                messages,
            )
            for level in ("用户记忆", "行为观察", "用户画像"):
                self.assertIn(level + "：", str(messages))
            request = SimpleNamespace(state=SimpleNamespace())
            data = sources(request, user="41", limit=20, offset=0)
            status = sources(request, user="41", status_only=True)
            self.assertEqual(data["sync"], status["sync"])
            self.assertNotIn("records", status)
            for kind in ("observation", "profile"):
                self.assertGreater(data["published_counts"][kind], 0)
            site = Site("41", "extended")
            with closing(site.db), closing(site.engine):
                return (
                    data["sync"]["completed_at"],
                    data["updated_at"],
                    site.visible()[site.identity_id]["name"],
                    messages,
                )

        first, updates, _, _ = run(False)
        verified, same, _, messages = run(False)
        self.assertEqual(generate.call_count, 2)
        self.assertGreater(verified, first)
        self.assertEqual(updates, same)
        self.assertIn("行为观察：无需重算", str(messages))
        with database.transaction() as c:
            c.execute("UPDATE portrait SET name='修复后' WHERE is_flash=1")
            self.assertEqual(c.rowcount, 1)
        forced, changed, name, messages = run(True)
        self.assertEqual(name, "修复后")
        self.assertEqual(generate.call_count, 4)
        self.assertGreater(forced, verified)
        self.assertIn("用户画像：计算", str(messages))
        self.assertIn("行为观察：计算", str(messages))
        self.assertEqual(updates["memory"], changed["memory"])

    def test_mixed_and_repair(self):
        issues = Issues()
        self.assertTrue(spark.stage(self.tenant, "41", issues=issues))
        self.assertEqual(issues.count, 3)
        self.assertNotIn("private body", str(issues.samples))
        site = Site("41", "extended")
        with closing(site.db), closing(site.engine), site.write():
            self.assertEqual(set(site.get("spark_ack")), {"1", "4"})
            spark.acknowledge(site)
        with database.transaction() as c:
            c.execute("SELECT id FROM feed WHERE is_flash=1 ORDER BY id")
            self.assertEqual([r[0] for r in c], [1, 4])
            c.execute("UPDATE feed SET entity_context='',is_flash=0 WHERE id=1")
            c.execute("UPDATE feed SET entity_context='fixed' WHERE id=2")
        self.assertTrue(spark.stage(self.tenant, "41", initial=True, issues=Issues()))
        site = Site("41", "extended")
        with closing(site.db), closing(site.engine):
            self.assertEqual(set(site.get("spark_feed_keys")), {"1", "2", "4"})
            self.assertEqual(set(site.get("spark_ack")), {"2"})

    def test_epoch_seed_and_incremental_scan(self):
        with (
            patch.multiple(backlog, PROFILE="portrait", FEED="feed"),
            database.transaction() as cur,
        ):
            settings = policy.load()
            cur.execute("UPDATE feed SET is_flash=1")
            cur.execute("UPDATE portrait SET update_time='1798441707000'")
            cur.execute("UPDATE feed SET type=1, update_time='1798441707' WHERE id=1")
            backlog.scan(cur, self.tenant, settings, 1798441710)
            cur.execute("SELECT activity FROM spark_persona_core_schedule_queue WHERE user_id='41'")
            self.assertEqual(cur.fetchall(), [(1798441707,)])
            cur.execute("UPDATE portrait SET update_time='1798441711'")
            cur.execute("UPDATE feed SET is_flash=0, update_time='1798441712123' WHERE id=1")
            backlog.scan(cur, self.tenant, settings, 1798441715)
            cur.execute("""SELECT last_seen_at FROM spark_persona_core_schedule_queue
                           WHERE user_id='41'""")
            self.assertEqual(cur.fetchall(), [(1798441712.123,)])

    def test_login_migration(self):
        path = Path(__file__).resolve().parents[2] / "db/external/migrate_last_login_time.sql"
        sql = path.read_text().replace("spark.", self.tenant + ".")
        # Keep both runs inside the isolated test transaction.
        sql = sql.split("BEGIN;", 1)[1].strip().removesuffix("COMMIT;")
        with database.transaction() as c:
            c.execute("""CREATE TABLE spark_ai_assistant_user_portrait(
                last_login_time bigint, is_flash smallint DEFAULT 1)""")
            c.execute("""INSERT INTO spark_ai_assistant_user_portrait(last_login_time)
                         VALUES (1798441707123), (NULL)""")
            c.execute("""CREATE FUNCTION login_dirty() RETURNS trigger AS $$
                BEGIN NEW.is_flash := 0; RETURN NEW; END; $$ LANGUAGE plpgsql""")
            c.execute("""CREATE TRIGGER portrait_changed BEFORE UPDATE OF last_login_time
                         ON spark_ai_assistant_user_portrait FOR EACH ROW
                         EXECUTE PROCEDURE login_dirty()""")
            c.execute(sql)
            c.execute(sql)
            c.execute("""SELECT last_login_time FROM spark_ai_assistant_user_portrait
                         ORDER BY last_login_time NULLS LAST""")
            self.assertEqual(c.fetchall(), [("1798441707123",), (None,)])
            c.execute("""UPDATE spark_ai_assistant_user_portrait
                         SET last_login_time='2026-12-28' RETURNING is_flash""")
            self.assertEqual(c.fetchall(), [(0,), (0,)])

    def test_login_epoch(self):
        with database.transaction() as c:
            c.execute("""INSERT INTO portrait(uid,last_login_time) VALUES
                (42,' 1798441707 '),(43,'1798441707123'),(44,'2026-12-28T15:08:27+08:00'),
                (45,'  '),(46,'invalid'),(47,'2026-02-30'),(48,repeat('9',255))""")
            rows = backlog.source_query(
                c, f"SELECT {backlog.LOGIN_EPOCH} FROM portrait ORDER BY uid", ()
            )
            self.assertEqual(
                [row[0] for row in rows],
                [0, 1798441707, 1798441707.123, 1798441707, 0, 0, 0, 0],
            )

    def test_bad_time_does_not_abort_scan(self):
        with database.transaction() as c:
            c.execute("UPDATE feed SET update_time='1798441707123' WHERE id=1")
            rows = backlog.source_query(
                c, f"SELECT id,{backlog.SOURCE_EPOCH} FROM feed ORDER BY id", ()
            )
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[0], (1, 1798441707.123))
            c.execute("SELECT 1")

    def test_partial_and_all_invalid(self):
        with patch.object(Site, "sync", return_value={"state": "succeeded"}) as sync:
            self.assertEqual(spark_sync.run("41", False, lambda _: None, True), 1)
            row = backlog.history(self.tenant)["items"][0]
            self.assertEqual(row["state"], "partial")
            self.assertTrue(
                any(
                    "id=2" in x and "entity_context" in x
                    for x in row["details"]["issues"]
                )
            )
            with database.transaction() as cur:
                cur.execute("UPDATE feed SET entity_context=''")
            self.assertEqual(spark_sync.run("41", False, lambda _: None, False), 1)
            self.assertEqual(sync.call_count, 1)
            self.assertEqual(
                backlog.history(self.tenant)["items"][0]["state"], "failed"
            )

    def test_manual_continues_and_records(self):
        with database.transaction() as c:
            c.execute(
                "INSERT INTO feed(id,uid,type,entity_context,update_time) VALUES (5,42,5,'ok','2025-01-01')"
            )
        messages = []
        with patch.object(
            Site, "sync", side_effect=[RuntimeError("secret"), {"state": "succeeded"}]
        ) as sync:
            self.assertEqual(spark_sync.run("", False, messages.append, True), 1)
            self.assertEqual(sync.call_count, 2)
        self.assertNotIn("secret", str(messages))
        self.assertNotIn("private body", str(messages))
        self.assertIn("共 2 个用户，6 条记录", messages[1])
        self.assertIn("uid=41 画像 1 条，行为 4 条，合计 5 条", messages[2])
        self.assertIn("uid=42 画像 0 条，行为 1 条，合计 1 条", messages[3])
        self.assertIn("[1/2] uid=41 读取", messages[4])
        self.assertIn("用户进度 2/2（100.0%）", messages)
        self.assertIn("成功 1 个", messages[-1])
        rows = backlog.history(self.tenant)["items"]
        self.assertEqual([r["state"] for r in rows], ["succeeded", "failed"])
        self.assertEqual(rows[1]["details"]["skipped"], 3)

    def test_scheduler_and_manual_claim_different_users(self):
        from time import time

        from personainsight.workers import execution, policy
        from personainsight.workers.dispatch import Dispatcher

        tenant = self.tenant
        now = time()
        dispatcher = Dispatcher(tenant, policy.load(), None)
        self.addCleanup(dispatcher.pool.shutdown)
        with database.transaction() as c:
            c.execute(
                "INSERT INTO feed(id,uid,type,entity_context,update_time) VALUES (5,42,5,'ok','2025-01-01')"
            )
            backlog.enqueue(
                c,
                tenant,
                dispatcher.p,
                [
                    (
                        backlog.prefix(tenant, "extended") + "41",
                        "extended",
                        -1,
                        "spark",
                        now,
                        now,
                        "a",
                    )
                ],
                now,
            )
            (scheduled,) = dispatcher.claim(c, now)

        def publish(*, resources, **kwargs):
            active = backlog.active_users(tenant)
            self.assertEqual({r["uid"] for r in active}, {"41", "42"})
            self.assertEqual(active[-1]["id"], resources.lease_id)
            self.assertEqual(backlog.active_users(tenant + "_other"), [])
            self.assertIsNone(execution.claim(tenant, "42", "manual_spark", 120))
            with database.transaction() as c:
                backlog.enqueue(
                    c,
                    tenant,
                    dispatcher.p,
                    [
                        (
                            backlog.prefix(tenant, "extended") + "42",
                            "extended",
                            -1,
                            "spark",
                            now,
                            now,
                            "b",
                        )
                    ],
                    now,
                )
                self.assertFalse(dispatcher.claim(c, time()))
            return {"state": "succeeded"}

        messages = []
        with patch.object(Site, "sync", side_effect=publish) as sync:
            self.assertEqual(
                spark_sync.run("", False, messages.append, True), 0, messages
            )
            self.assertEqual(sync.call_count, 1)
        self.assertIn("uid=41 busy", str(messages))
        self.assertIn("跳过用户 1 个", messages[-1])
        self.assertEqual([r["uid"] for r in backlog.active_users(tenant)], ["41"])
        dispatcher.finish(scheduled, {"state": "succeeded"}, time())
        self.assertEqual(backlog.active_users(tenant), [])
        with database.transaction() as c:
            (released,) = dispatcher.claim(c, time())
            self.assertEqual(released.uid, "42")

    def test_expired_manual_run_cannot_finish_new_claim(self):
        from personainsight.workers import execution

        tenant = self.tenant
        old = execution.claim(tenant, "41", "manual_spark", 120)
        with database.transaction() as cur:
            cur.execute(
                "UPDATE spark_persona_core_schedule_lease SET expires_at=0 WHERE execution_id=%s",
                (old,),
            )
        self.assertEqual(backlog.active_users(tenant), [])
        new = execution.claim(tenant, "41", "manual_spark", 120)
        self.assertNotEqual(old, new)
        with self.assertRaises(RuntimeError):
            execution.finish(tenant, old, {"state": "succeeded"})
        self.assertEqual(backlog.active_users(tenant)[0]["id"], new)
        execution.finish(tenant, new, {"state": "succeeded"})
        self.assertEqual(
            [r["state"] for r in backlog.history(tenant)["items"]],
            ["succeeded", "interrupted"],
        )
