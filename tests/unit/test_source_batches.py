import os
from collections import Counter
from threading import Barrier, get_ident
from unittest import TestCase
from unittest.mock import patch

from personainsight.workers import policy, source_batches


class BatchTests(TestCase):
    def test_old_configs_and_limits(self):
        raw = policy.file_policy().model_dump()
        for k in ("source_workers", "users_per_worker"):
            raw["daily"].pop(k)
        saved = policy.Policy.model_validate(raw)
        self.assertEqual(
            (
                saved.daily.scan_minutes,
                saved.daily.source_workers,
                saved.daily.users_per_worker,
            ),
            (10, 5, 100),
        )
        for key, value in (
            ("source_workers", 0),
            ("source_workers", 65),
            ("users_per_worker", 0),
        ):
            with self.assertRaises(ValueError):
                policy.Policy.model_validate(
                    {**raw, "daily": {**raw["daily"], key: value}}
                )

    def test_round_distributes_unique_users(self):
        p = policy.file_policy()
        barrier = Barrier(5, timeout=5)
        users = {}

        def stage(tenant, row, retry_seconds):
            worker = get_ident()
            if worker not in users:
                users[worker] = []
                barrier.wait()
            users[worker].append(row)

        with (
            patch.object(source_batches.spark, "enabled", return_value=True),
            patch.object(source_batches, "candidates", return_value=list(range(500))),
            patch.object(source_batches, "stage_one", side_effect=stage),
        ):
            source_batches.run("demo", p, lambda: False)
        self.assertEqual([len(rows) for rows in users.values()], [100] * 5)
        self.assertEqual(
            Counter(uid for rows in users.values() for uid in rows), Counter(range(500))
        )

    def test_stop_survives_environment_and_blocks_source_rounds(self):
        p = policy.file_policy()
        p.active_mode = "stop"
        with patch.dict(os.environ, DAILY_ENABLED="1", INIT_ENABLED="1"):
            p = policy.effective(p)
        self.assertFalse(p.initialization.enabled or p.daily.enabled)
        with patch.object(source_batches, "candidates") as fetch:
            source_batches.run("demo", p, lambda: False)
            fetch.assert_not_called()
