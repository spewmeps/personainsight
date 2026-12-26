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
