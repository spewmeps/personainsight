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

    def test_busy_once_reports_pending_without_writes(self):
        from personainsight.cli import spark_sync, worker_service

        for users in ([], ["42"]):
            with (
                self.subTest(users=users),
                patch("sys.argv", ["worker", "--once"]),
                patch.object(worker_service, "configure"),
                patch.object(worker_service.spark, "enabled", return_value=True),
                patch.object(worker_service, "report") as report,
                patch.object(worker_service, "preflight") as prepare,
                patch.object(spark_sync, "preview", return_value=users) as preview,
                patch.object(spark_sync, "run") as sync,
            ):
                self.assertEqual(worker_service.run(local_pid=42), int(bool(users)))
                preview.assert_called_once_with(report)
                self.assertIn("本次手动同步 0 条", report.call_args_list[0].args[0])
                prepare.assert_not_called()
                sync.assert_not_called()
