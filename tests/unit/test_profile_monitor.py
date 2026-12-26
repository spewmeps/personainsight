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
