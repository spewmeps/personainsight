"""Run with python -m unittest test_profile_schedule. SQL tests use rollback."""

import os
from datetime import datetime
from time import time
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from personainsight.repositories.database import transaction
from personainsight.workers import backlog, policy
from personainsight.workers.dispatch import (
    Counter,
    DeferredCall,
    Dispatcher,
    Resources,
    choose_lane,
    limits,
    recover,
)


class PolicyTests(TestCase):
    def test_windows(self):
        p = policy.load()

        def caps(day, h):
            return limits(
                p, datetime.fromisoformat(f"2026-12-{day}T{h}:00+08:00").timestamp()
            )

        for day, hour, cap in [
            (21, "08:59", 30),
            (21, "09:00", 10),
            (25, "17:59", 10),
            (25, "18:00", 30),
            (26, "09:00", 50),
            (27, "23:59", 50),
        ]:
            self.assertEqual(caps(day, hour), (cap, cap, False))
        p.daily.mode = "balanced"
        self.assertEqual(caps(21, "06:59"), (30, 30, False))
        self.assertEqual(caps(21, "07:00"), (5, 5, False))
        self.assertEqual(caps(26, "09:00"), (30, 30, False))
        p.daily.mode = "offpeak"
        self.assertEqual(caps(21, "09:00"), (1, 0, True))
        p.daily.mode = "custom"
        self.assertEqual(caps(21, "09:00"), (10, 10, False))
        p.daily.custom.append(p.daily.custom[0])
        with self.assertRaises(ValueError):
            policy.Policy.model_validate(p.model_dump())

    def test_window_workers(self):
        p = policy.file_policy()
        p.daily.mode = "custom"
        legacy = p.daily.custom[0].model_dump(exclude={"workers"})
        self.assertEqual(policy.Window.model_validate(legacy).workers, 1)
        p.daily.custom[0].workers = 3
        p.daily.custom[0].concurrency = 2
        p = policy.Policy.model_validate_json(p.model_dump_json())
        for hour, expected in [("08:59", 6), ("09:00", 10)]:
            at = datetime.fromisoformat(f"2026-12-21T{hour}+08:00")
            self.assertEqual(p.window(False, at), (expected, False))
            self.assertEqual(p.window(True, at), (expected, False))
        for workers in (0, 11):
            with self.assertRaises(ValueError):
                policy.Window.model_validate({**legacy, "workers": workers})

    def test_old_limits_ignored_in_active_and_saved_modes(self):
        raw = policy.file_policy().model_dump()
        raw["model"] = {"max_concurrency": 2, "uid_limit_10m": 1, "minute_limit": 1}
        raw["mode_settings"]["launch"] = {
            k: raw[k] for k in ("initialization", "daily", "model")
        }
        with patch.dict(os.environ, MODEL_MAX_CONCURRENCY="1", SYNC_UID_LIMIT_10M="1"):
            p = policy.effective(policy.Policy.model_validate(raw))
            self.assertEqual(
                p.window(False, datetime.fromisoformat("2026-12-26T09:00+08:00")),
                (50, False),
            )
            self.assertNotIn("model", p.model_dump())
            self.assertNotIn("model", p.mode_settings["launch"].model_dump())

    def test_weights(self):
        credit = Counter()
        w = policy.load().scheduler.share_percent["daily"]
        self.assertEqual(
            Counter(choose_lane(list(w), w, credit) for _ in range(100)), w
        )
        self.assertEqual(choose_lane(["normal", "safety"], w, credit), "safety")


@skipUnless(os.getenv("TEST_PROFILE_DB"), "set TEST_PROFILE_DB=1 for openGauss")
class DatabaseTests(TestCase):
    def test_dispatch_window_workers(self):
        tenant = uuid4().hex
        p = policy.file_policy()
        p.daily.mode = "custom"
        window = p.daily.custom[0]
        window.workers, window.concurrency = 3, 2
        p.daily.custom[1].concurrency = 1
        now = datetime.fromisoformat("2026-12-21T08:59+08:00").timestamp()
        d = Dispatcher(tenant, p, None)
        self.addCleanup(d.pool.shutdown)
        with transaction() as c:
            c.execute("SAVEPOINT worker_window")
            try:
                backlog.install(c)
                for uid in map(str, range(10)):
                    owner = backlog.prefix(tenant, "baseline") + uid
                    backlog.enqueue(
                        c,
                        tenant,
                        p,
                        [(owner, "baseline", int(uid) % 2 * 5, "local", now, now, uid)],
                        now,
                    )
                first = d.claim(c, now)
                self.assertEqual({w.init for w in first}, {True, False})
                self.assertEqual(
                    Counter(w.worker_index for w in first), {0: 2, 1: 2, 2: 2}
                )
                d.active = {w.owner: (w, None) for w in first}
                self.assertFalse(d.claim(c, now + 60))
            finally:
                c.execute("ROLLBACK TO worker_window")

    def test_shared_weekend_capacity_and_withdrawals(self):
        tenant = uuid4().hex
        p = policy.file_policy()
        now = datetime.fromisoformat("2026-12-26T09:00+08:00").timestamp()
        with transaction() as c, Resources() as resources:
            c.execute("SAVEPOINT worker_capacity")
            try:
                backlog.install(c)

                def push(uid, rank=0):
                    owner = backlog.prefix(tenant, "baseline") + uid
                    backlog.enqueue(
                        c,
                        tenant,
                        p,
                        [(owner, "baseline", rank, "local", now, now, uid)],
                        now,
                    )

                for uid in range(52):
                    push(str(uid))
                d = Dispatcher(tenant, p, resources)
                self.addCleanup(d.pool.shutdown)
                claimed = d.claim(c, now)
                self.assertEqual(
                    Counter(w.worker_index for w in claimed), {i: 10 for i in range(5)}
                )
                other = Dispatcher(tenant, p, resources)
                self.addCleanup(other.pool.shutdown)
                self.assertFalse(other.claim(c, now + 1))
                d.finish(claimed[0], {"state": "succeeded"}, now + 2)
                self.assertEqual(len(other.claim(c, now + 3)), 1)
                p.active_mode = "stop"
                push("withdraw", -1)
                (safe,) = other.claim(c, now + 4)
                self.assertEqual(safe.uid, "withdraw")
            finally:
                c.execute("ROLLBACK TO worker_capacity")

    def test_pipeline(self):
        tenant = uuid4().hex
        p = policy.load()
        now = int(time())
        with transaction() as c, Resources() as resources:
            backlog.install(c)
            c.execute("SAVEPOINT test_profile")
            try:
                d = Dispatcher(tenant, p, resources)
                key = backlog.prefix(tenant, "baseline") + "100001"

                def push(level, stamp):
                    backlog.enqueue(
                        c,
                        tenant,
                        p,
                        [(key, "baseline", level, "local", stamp, stamp, str(stamp))],
                        stamp,
                    )

                push(4, now - 3600)
                push(4, now)
                c.execute(
                    "SELECT first_seen_at,due_at,ready_at FROM spark_persona_core_schedule_queue WHERE owner_id=%s",
                    (key,),
                )
                first, due, ready = c.fetchone()
                self.assertEqual((first, due), (now - 3600, now - 3600 + 86400))
                self.assertLessEqual(ready, first + 14400)
                self.assertFalse(d.claim(c, now))
                c.execute(
                    "INSERT INTO spark_persona_core_profile_user_activity(owner_id,accessed_at) VALUES(%s,%s)",
                    (key, now),
                )
                backlog.signals(c, tenant, p, now)
                (w,) = d.claim(c, now)
                self.assertEqual(w.rank, 0)
                d.reserve(w)
                d.reserve(w)
                p.daily.enabled = False
                with self.assertRaises(DeferredCall):
                    d.reserve(w)
                p.daily.enabled = True
                d.finish(w, {"state": "error", "error": "Example"}, now)
                self.assertFalse(d.claim(c, now + 1))
                (w,) = d.claim(c, now + 61)
                recover(c, tenant)
                (w,) = d.claim(c, now + 62)
                d.finish(w, {"state": "succeeded", "version": "v"}, now + 63)
                page = backlog.history(tenant, limit=2)
                self.assertEqual(
                    [r["state"] for r in page["items"]], ["succeeded", "interrupted"]
                )
                self.assertFalse(page["queue"])
                self.assertEqual(
                    backlog.history(tenant, before=page["next_before"])["items"][0][
                        "calls"
                    ],
                    2,
                )
                self.assertFalse(backlog.history(tenant + "2")["items"])
                d.pool.shutdown()
            finally:
                c.execute("ROLLBACK TO test_profile")

    def test_spark(self):
        tenant = uuid4().hex
        with patch.dict(os.environ, MEM0_SOURCE_TENANT=tenant), transaction() as c:
            backlog.install(c)
            c.execute("SAVEPOINT test_profile")
            try:
                p = policy.load()
                now = int(time())
                uid = int(uuid4().hex[:14], 16)
                c.execute(
                    f"INSERT INTO {backlog.PROFILE}(uid,w3id,name,last_login_time) VALUES(%s,'test','test',%s)",
                    (uid, str(now * 1000)),
                )
                backlog.scan(c, tenant, p, now + 2)
                backlog.scan(c, tenant, p, now + 3)
                c.execute(
                    "SELECT priority_level FROM spark_persona_core_schedule_queue WHERE user_id=%s AND tenant_id=%s",
                    (str(uid), tenant),
                )
                self.assertEqual(c.fetchall(), [(5,)])
                c.execute(
                    f"INSERT INTO {backlog.FEED}(id,uid,type,update_time) VALUES(%s,%s,3,%s)",
                    (
                        uid,
                        uid,
                        datetime.fromtimestamp(now + 10).astimezone().isoformat(),
                    ),
                )
                backlog.scan(c, tenant, p, now + 15)
                c.execute(
                    "SELECT priority_level FROM spark_persona_core_schedule_queue WHERE user_id=%s AND tenant_id=%s",
                    (str(uid), tenant),
                )
                self.assertEqual(c.fetchone()[0], 3)
            finally:
                c.execute("ROLLBACK TO test_profile")

    def test_publish_and_query(self):
        from contextlib import closing

        from personainsight.providers.memory.mem0.client import Engine
        from personainsight.services.site import Site

        tenant = "dispatcher-test-" + uuid4().hex
        with patch.dict(os.environ, MEM0_TENANT=tenant), Resources() as res:
            d = Dispatcher(tenant, policy.load(), res)
            s = Site("zhang", "baseline")
            with closing(s.db), closing(s.engine):
                try:
                    with transaction() as c:
                        backlog.install(c)
                    s.execute(
                        """INSERT INTO spark_persona_core_sync_task
                           (owner_id,version,state,attempt_count,next_retry_at,error_message)
                           VALUES(%s,'old','retry_wait',3,123,'ValueError')""",
                        (s.owner,),
                    )
                    backlog.signal(s)
                    with (
                        patch.object(Engine, "rows", return_value=[]),
                        patch.object(
                            Engine,
                            "reconcile",
                            side_effect=lambda claims, **kw: {
                                str(i): v for i, v in enumerate(claims)
                            },
                        ),
                        patch(
                            "personainsight.services.site.generate",
                            return_value={
                                "current_focus": {"text": "", "refs": []},
                                "preferences": {"text": "", "refs": []},
                                "memories": [],
                            },
                        ),
                    ):
                        d.tick()
                        self.assertIn(s.owner, d.active)
                        _, f = d.active[s.owner]
                        self.assertEqual(f.result(timeout=15)["state"], "succeeded")
                        d.collect()
                    page = backlog.history(tenant, s.uid)
                    self.assertEqual(
                        page["items"][0]["version"], s.manifest()["version"]
                    )
                    self.assertEqual(page["items"][0]["state"], "succeeded")
                    self.assertEqual(
                        s.execute(
                            """SELECT state,next_retry_at,attempt_count,error_message
                               FROM spark_persona_core_sync_task WHERE owner_id=%s AND version='old'""",
                            (s.owner,),
                        ).fetchone(),
                        ("superseded", 0, 3, "ValueError"),
                    )
                    self.assertEqual(page["items"][0]["level_no"], 0)
                    backlog.signal(s)
                    d.tick()
                    self.assertFalse(d.active)
                finally:
                    d.pool.shutdown()
                    with transaction() as c:
                        for table in (
                            "spark_persona_core_schedule_model_call",
                            "spark_persona_core_schedule_execution",
                            "spark_persona_core_schedule_queue",
                        ):
                            c.execute(
                                f"DELETE FROM {table} WHERE tenant_id=%s", (tenant,)
                            )
                        for table in (
                            "spark_persona_core_profile_user_activity",
                            "spark_persona_core_source_change_log",
                            "spark_persona_core_sync_source_state",
                            "spark_persona_core_memory_delete_task",
                            "spark_persona_core_memory_source_ref",
                            "spark_persona_core_sync_audit_log",
                            "spark_persona_core_sync_task",
                            "spark_persona_core_source_record",
                            "spark_persona_core_sync_user_state",
                            "spark_persona_core_source_revision",
                            "spark_persona_core_sync_pending_user",
                        ):
                            c.execute(
                                f"DELETE FROM {table} WHERE owner_id=%s", (s.owner,)
                            )

    def test_deadline_and_paused_schedule(self):
        tenant = uuid4().hex
        p = policy.load()
        with transaction() as c, Resources() as res:
            backlog.install(c)
            c.execute("SAVEPOINT profile_deadline")
            try:
                now = int(time())
                key = backlog.prefix(tenant, "baseline") + "100001"
                d = Dispatcher(tenant, p, res)
                backlog.enqueue(
                    c,
                    tenant,
                    p,
                    [(key, "baseline", 4, "local", now - 83000, now - 82000, "a")],
                    now,
                )
                p.daily.enabled = False
                self.assertFalse(d.claim(c, now))
                p.daily.enabled = True
                (w,) = d.claim(c, now)
                self.assertEqual(w.lane, "compensation")
                d.finish(w, {"state": "deferred"}, now)
                d.report("forecast")
                self.assertEqual(
                    backlog.history(tenant)["items"][0]["details"]["pending"], 1
                )
                d.pool.shutdown()
            finally:
                c.execute("ROLLBACK TO profile_deadline")
