"""Exercise the dashboard's real openGauss queries without leaving test data."""

import os
from datetime import datetime
from unittest import TestCase, skipUnless
from uuid import uuid4

from personainsight.core.config import TZ
from personainsight.repositories.console import generation_tasks
from personainsight.repositories.database import transaction
from personainsight.workers.backlog import history, prefix
from personainsight.workers.monitor import summary


@skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
class MonitorTests(TestCase):
    def test_sync_progress_log(self):
        from time import time

        from personainsight.workers import dispatch, policy

        tenant = uuid4().hex
        worker = dispatch.Dispatcher(tenant, policy.file_policy(), None)
        self.addCleanup(worker.pool.shutdown)
        with transaction() as c:
            c.execute("SAVEPOINT progress_log")
            try:
                with self.assertLogs(dispatch.progress, level="INFO") as logs:
                    worker.report("forecast")
                self.assertIn("待同步=0", logs.output[0])
                now = time()
                for i, state in enumerate(("queued", "queued", "running", "failed")):
                    c.execute(
                        """INSERT INTO spark_persona_core_schedule_queue
                        (owner_id,tenant_id,user_id,dataset,priority_level,source_kind,first_seen_at,last_seen_at,ready_at,retry_at,state)
                        VALUES(%s,%s,%s,'extended',3,'local',1,2,3,%s,%s)""",
                        (
                            tenant + str(i),
                            tenant,
                            str(i),
                            now + 600 if i == 1 else 0,
                            state,
                        ),
                    )
                for age in (10, 20, 70):
                    c.execute(
                        """INSERT INTO spark_persona_core_schedule_execution
                        (tenant_id,user_id,priority_level,started_at) VALUES(%s,'42',3,%s)""",
                        (tenant, now - age),
                    )
                with self.assertLogs(dispatch.progress, level="INFO") as logs:
                    worker.report("forecast")
                line = logs.output[0]
                self.assertIn(
                    "队列总数=4 待同步=2（已到执行时间=1 等待合并或重试=1）", line
                )
                self.assertIn("运行中=1 已失败=1 逾期=0", line)
                self.assertIn(
                    "近1分钟常规派发=2 近10分钟UID已用=1/300 剩余UID额度=299", line
                )
            finally:
                c.execute("ROLLBACK TO progress_log")

    def test_generation_tasks(self):
        tenant = uuid4().hex
        owner = prefix(tenant, "extended") + "42"
        with transaction() as cur:

            def read(section, offset=0):
                return generation_tasks(cur, tenant, owner, "42", section, offset, 1)

            cur.execute("SAVEPOINT task_panel")
            try:
                self.assertIsNone(read("summary")["pending"])
                cur.execute(
                    """INSERT INTO spark_persona_core_sync_pending_user(owner_id,changed_at)
                       VALUES(%s,current_timestamp)""",
                    (owner,),
                )
                self.assertEqual(read("summary")["pending"]["state"], "unscanned")
                cur.execute(
                    """INSERT INTO spark_persona_core_schedule_queue
                       (owner_id,tenant_id,user_id,dataset,priority_level,source_kind,first_seen_at,last_seen_at,ready_at)
                       VALUES(%s,%s,'42','extended',3,'local',1,2,3)""",
                    (owner, tenant),
                )
                cur.execute(
                    """INSERT INTO spark_persona_core_source_change_log
                       (owner_id,source_id,source_version,operation,checksum,confirmed_at)
                       VALUES(%s,'a',1,'INSERT','1',NULL),(%s,'b',1,'INSERT','2',NULL),
                       (%s,'c',1,'INSERT','3',current_timestamp),(%s,'d',1,'INSERT','4',NULL)""",
                    (owner, owner, owner, owner + "9"),
                )
                pending = read("pending")
                self.assertEqual(pending["pending"]["state"], "queued")
                self.assertEqual(pending["change_count"], 2)
                self.assertEqual(pending["items"][0]["source_id"], "b")
                self.assertEqual(read("pending", 1)["items"][0]["source_id"], "a")
                for dataset, state, calls in [
                    ("extended", "succeeded", 0),
                    ("extended", "partial", 2),
                    ("extended", "running", 1),
                    ("extended", "failed", 1),
                    ("baseline", "succeeded", 1),
                ]:
                    cur.execute(
                        """INSERT INTO spark_persona_core_schedule_execution
                           (owner_id,tenant_id,user_id,dataset,state,model_call_count,started_at,finished_at)
                           VALUES(%s,%s,'42',%s,%s,%s,1,2)""",
                        (owner, tenant, dataset, state, calls),
                    )
                processed = read("processed")
                self.assertEqual(processed["processed"], 2)
                self.assertEqual(processed["items"][0]["model_call_count"], 2)
                self.assertEqual(
                    read("processed", 1)["items"][0]["model_call_count"], 0
                )
                self.assertEqual(read("summary")["items"], [])
            finally:
                cur.execute("ROLLBACK TO task_panel")

    def test_overview(self):
        tenant = uuid4().hex
        now = datetime.now(TZ)
        t = now.timestamp() - 1
        with transaction() as c:
            c.execute("SAVEPOINT dashboard")
            try:
                for dataset in ("baseline", "extended"):
                    owner = prefix(tenant, dataset) + "42"
                    c.execute(
                        """INSERT INTO spark_persona_core_sync_audit_log(owner_id,version,watermark,state,counters)
                        VALUES(%s,'1',0,'succeeded','{}')""",
                        (owner,),
                    )
                    c.execute(
                        """INSERT INTO spark_persona_core_source_change_log(owner_id,source_id,source_version,operation,checksum,confirmed_at)
                        VALUES(%s,'a',1,'INSERT','1',%s)""",
                        (owner, now if dataset == "extended" else None),
                    )
                for state, uid in (
                    ("failed", None),
                    ("succeeded", None),
                    ("retry_wait", "42"),
                    ("succeeded", "42"),
                ):
                    c.execute(
                        """INSERT INTO spark_persona_core_schedule_execution(tenant_id,user_id,source_kind,state,started_at,finished_at,due_at,priority_level)
                        VALUES(%s,%s,%s,%s,%s,%s,%s,2)""",
                        (
                            tenant,
                            uid,
                            "local" if uid else "scan",
                            state,
                            t,
                            t,
                            t if uid else None,
                        ),
                    )
                c.execute(
                    """INSERT INTO spark_persona_core_schedule_queue(owner_id,tenant_id,user_id,dataset,priority_level,source_kind,first_seen_at,last_seen_at,due_at,ready_at)
                    VALUES(%s,%s,'42','extended',2,'local',%s,%s,%s,%s)""",
                    (owner, tenant, t, t, t, t),
                )
                c.execute(
                    "UPDATE spark_persona_core_schedule_execution SET error_message='SQLSTATE=42703 缺少字段' WHERE tenant_id=%s AND state='failed'",
                    (tenant,),
                )
                result = summary(tenant, 7)
                self.assertEqual(
                    next(
                        t["error"] for t in result["timers"] if t["state"] == "failed"
                    ),
                    "SQLSTATE=42703 缺少字段",
                )
                self.assertEqual(len(result["daily"]), 7)
                self.assertEqual(sum(d["timer_errors"] for d in result["daily"]), 1)
                last = result["daily"][-1]
                self.assertEqual(
                    (
                        last["changes"],
                        last["confirmed"],
                        last["published"],
                        last["users"],
                    ),
                    (2, 1, 2, 1),
                )
                self.assertEqual(
                    result["deadlines"],
                    [{"level": 2, "total": 2, "timely": 1, "pending": 1}],
                )
                self.assertEqual(
                    len(
                        history(
                            tenant,
                            kind="timer",
                            day=datetime.fromtimestamp(t, TZ).date(),
                        )["items"]
                    ),
                    2,
                )
                self.assertEqual(
                    len(history(tenant, kind="user", state="retry_wait")["items"]), 1
                )
                self.assertFalse(summary(tenant + "x", 7)["timers"])
            finally:
                c.execute("ROLLBACK TO dashboard")

    def test_empty_scan_and_filtered_history(self):
        from unittest.mock import patch

        from personainsight.workers.backlog import record_scan

        tenant = uuid4().hex
        with transaction() as c:
            c.execute("SAVEPOINT empty_scan")
            try:
                self.assertIsNone(history(tenant)["latest_scan"])
                with patch("personainsight.workers.backlog.time", return_value=1100):
                    record_scan(c, tenant, 1099, 600)
                    view = history(tenant, uid="999", state="failed")
                    self.assertFalse(view["items"])
                    self.assertFalse(view["latest_scan"]["stale"])
                    self.assertEqual(view["latest_scan"]["details"]["ready"], 0)
                    self.assertEqual(history(tenant)["items"][0]["state"], "succeeded")
                self.assertTrue(history(tenant)["latest_scan"]["stale"])
                self.assertIsNone(history(tenant + "other")["latest_scan"])
                c.execute(
                    """INSERT INTO spark_persona_core_schedule_queue(owner_id,tenant_id,user_id,dataset,priority_level,source_kind,first_seen_at,last_seen_at,due_at,ready_at)
                    VALUES(%s,%s,'42','extended',2,'local',1,1,1,1)""",
                    (tenant, tenant),
                )
                record_scan(c, tenant, 1101, 60)
                self.assertEqual(history(tenant)["latest_scan"]["details"]["ready"], 1)
                record_scan(c, tenant, 1102, 600, source_pending=0)
                self.assertEqual(
                    history(tenant)["latest_scan"]["details"]["source_pending"], 0
                )
                c.execute(
                    """INSERT INTO spark_persona_core_schedule_execution(tenant_id,source_kind,state,started_at,finished_at,error_message)
                    VALUES(%s,'scan','failed',1103,1104,'SQLSTATE=42703')""",
                    (tenant,),
                )
                self.assertEqual(
                    history(tenant)["latest_scan"]["error"], "SQLSTATE=42703"
                )
            finally:
                c.execute("ROLLBACK TO empty_scan")

    def test_empty_legacy_worker_scan(self):
        from unittest.mock import patch

        from personainsight.workers import scheduler

        tenant = uuid4().hex
        with transaction() as cur:
            cur.execute("SAVEPOINT empty_worker")
            try:
                with (
                    patch.dict(
                        os.environ, MEM0_TENANT=tenant, MEM0_SOURCE_TENANT=tenant
                    ),
                    patch.object(scheduler, "ACCOUNTS", {}),
                    patch.object(scheduler.spark, "pending", return_value=[]),
                ):
                    queue = scheduler.SyncQueue(None)
                    self.assertEqual(queue.discover(), [])
                    self.assertEqual(queue.discover(), [])
                rows = history(tenant)["items"]
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["details"]["source_pending"], 0)
            finally:
                cur.execute("ROLLBACK TO empty_worker")
