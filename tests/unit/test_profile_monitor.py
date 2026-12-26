"""Exercise the dashboard's real openGauss queries without leaving test data."""

import os
from datetime import datetime
from unittest import TestCase, skipUnless
from uuid import uuid4

from personainsight.core.config import TZ
from personainsight.repositories.database import transaction
from personainsight.workers.backlog import history, prefix
from personainsight.workers.monitor import summary


@skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
class MonitorTests(TestCase):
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
