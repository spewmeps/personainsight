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
