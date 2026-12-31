"""Exercise revisions, concurrent writers and hot reload against an isolated tenant."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from personainsight.repositories.database import transaction
from personainsight.workers import backlog, policy
from personainsight.workers import policy_store as store
from personainsight.workers.dispatch import Dispatcher


@skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
class PolicyStoreTests(TestCase):
    def setUp(self):
        self.tenant = uuid4().hex
        with transaction() as cur:
            backlog.install(cur)

    def tearDown(self):
        with transaction() as cur:
            for t in (
                "spark_persona_core_schedule_policy_runtime",
                "spark_persona_core_schedule_policy_revision",
            ):
                cur.execute(f"DELETE FROM {t} WHERE tenant_id=%s", (self.tenant,))

    def test_race(self):
        s = store.snapshot(self.tenant)
        barrier = Barrier(2)

        def save(cap):
            p = policy.Policy.model_validate(s["config"])
            p.model.max_concurrency = cap
            barrier.wait()
            try:
                return store.publish(self.tenant, "test", 0, s["fingerprint"], p)
            except store.Conflict:
                return "conflict"

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(save, [14, 16]), [1, "conflict"])
        self.assertEqual(len(store.snapshot(self.tenant)["history"]), 2)

    def test_reload_and_restore(self):
        tenant = self.tenant
        s = store.snapshot(tenant)
        p = policy.Policy.model_validate(s["config"])
        p.daily.mode = "fast"
        store.publish(tenant, "test", 0, s["fingerprint"], p)
        with patch.object(policy, "file_policy", side_effect=AssertionError):
            record = store.snapshot(tenant)
            with self.assertRaises(store.Conflict):
                store.publish(tenant, "other", 0, s["fingerprint"], p)
            d = Dispatcher(tenant, p, None)
            self.addCleanup(d.pool.shutdown)
            with patch.dict(os.environ, MODEL_MAX_CONCURRENCY="12"):
                d.tick()
            status = store.snapshot(tenant)["runtime"]
            self.assertEqual(status["revision"], 1)
            self.assertEqual(status["config"]["model"]["max_concurrency"], 12)
            self.assertIn("model.max_concurrency", status["overrides"])
            self.assertTrue(status["fresh"])
            self.assertEqual(
                store.publish(tenant, "test", 1, record["fingerprint"], restore=0), 2
            )
            d.next_reload = 0
            d.tick()
            self.assertEqual(d.p.model_dump(), s["effective"])
            self.assertEqual(store.snapshot(tenant)["runtime"]["revision"], 2)
        self.assertEqual(store.snapshot(tenant + "other")["revision"], 0)

    def test_stop_and_restore_worker_settings(self):
        tenant = self.tenant
        initial = store.snapshot(tenant)
        saved = policy.Policy.model_validate(initial["config"])
        saved.active_mode = "stable"
        saved.initialization.enabled = False
        saved.daily.source_workers = 3
        saved.daily.users_per_worker = 70
        store.publish(tenant, "test", 0, initial["fingerprint"], saved)
        current = store.snapshot(tenant)
        paused = saved.model_copy(deep=True)
        paused.mode_settings["stable"] = policy.Settings(
            daily=saved.daily, initialization=saved.initialization, model=saved.model
        )
        paused.active_mode = "stop"
        paused.daily.enabled = False
        store.publish(tenant, "test", 1, current["fingerprint"], paused)
        _, loaded = store.read(tenant)
        self.assertTrue(loaded.stopped)
        self.assertEqual(loaded.mode_settings["stable"].daily.source_workers, 3)
        d = Dispatcher(tenant, loaded, None)
        self.addCleanup(d.pool.shutdown)
        with patch.object(backlog, "scan") as scan:
            d.maintenance()
            scan.assert_not_called()
        store.publish(tenant, "test", 2, store.snapshot(tenant)["fingerprint"], restore=1)
        d.reload_policy()
        self.assertFalse(d.p.stopped)
        self.assertEqual(d.p.daily.users_per_worker, 70)
        self.assertEqual(d.p.daily.source_workers, 3)
