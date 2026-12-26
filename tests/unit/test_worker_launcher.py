import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from personainsight.cli import worker


class WorkerLauncherTests(unittest.TestCase):
    def test_no_signal_to_unrelated_process(self):
        with TemporaryDirectory() as tmp:
            pid = Path(tmp) / "worker.pid"
            pid.write_text(str(os.getpid()))
            with (
                patch.object(worker, "PID", pid),
                self.assertRaisesRegex(SystemExit, "其他进程"),
            ):
                worker.current()
            self.assertTrue(pid.exists())

    def test_stale_pid_clears_readiness(self):
        with TemporaryDirectory() as tmp:
            pid = Path(tmp) / "worker.pid"
            ready = Path(tmp) / "worker.ready"
            pid.write_text("2147483647")
            ready.touch()
            with patch.multiple(worker, PID=pid, READY=ready):
                self.assertIsNone(worker.current())
            self.assertFalse(pid.exists())
            self.assertFalse(ready.exists())

    def test_once_leaves_background_worker_state_untouched(self):
        from personainsight.cli import worker_service

        with (
            patch("sys.argv", ["worker", "--once"]),
            patch.object(worker, "current") as current,
            patch.object(worker_service, "main", return_value=0) as once,
        ):
            self.assertEqual(worker.main(), 0)
            once.assert_called_once_with()
            current.assert_not_called()

    def test_other_scheduler_blocks_duplicate_start(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(worker, "STATE", Path(tmp)),
            patch.object(worker, "current", return_value=None),
            patch.object(worker, "tenant_status", return_value=True),
            patch.object(worker, "start") as start,
            patch("sys.argv", ["worker"]),
            patch("builtins.print"),
        ):
            self.assertEqual(worker.main(), 1)
            start.assert_not_called()
            self.assertEqual(worker.status(None), 0)

    def test_unknown_is_distinct_from_unlocked(self):
        with patch("builtins.print"):
            with patch.object(worker, "tenant_status", return_value=False):
                self.assertEqual(worker.status(None), 3)
            with patch(
                "personainsight.repositories.database.transaction",
                side_effect=RuntimeError("secret"),
            ):
                self.assertEqual(worker.status(None), 1)

    @unittest.skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
    def test_status_tracks_another_session_and_tenant(self):
        from contextlib import closing
        from uuid import uuid4

        from personainsight.repositories.database import connect

        tenant = "probe_" + uuid4().hex
        with patch.dict(os.environ, MEM0_TENANT=tenant), patch("builtins.print"):
            self.assertEqual(worker.status(None), 3)
            with closing(connect()) as conn, conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_lock(2014,hashtext(%s))", (tenant,))
                self.assertEqual(worker.status(None), 0)
                with patch.dict(os.environ, MEM0_TENANT=tenant + "_other"):
                    self.assertEqual(worker.status(None), 3)
                cur.execute("SELECT pg_advisory_unlock(2014,hashtext(%s))", (tenant,))
                self.assertTrue(cur.fetchone()[0])
                self.assertEqual(worker.status(None), 3)
