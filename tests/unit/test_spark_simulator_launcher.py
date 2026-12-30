import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux launcher")
class SparkLauncherTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        script = Path("example/start_spark_simulator.sh")
        self.launcher = self.root / script
        self.launcher.parent.mkdir()
        root = Path(__file__).resolve().parents[2]
        shutil.copy(root / script, self.launcher)
        (self.root / "scripts").symlink_to(root / "scripts", target_is_directory=True)
        (self.root / "example/spark_simulator.py").write_text(
            "import sys,time\nprint(*sys.argv[1:])\n"
            "if not {'--once','--dry-run'}.intersection(sys.argv): time.sleep(60)\n"
        )
        self.pid = self.root / ".runtime/spark-writer.pid"

    def command(self, *args, success=True):
        result = subprocess.run(
            ["bash", str(self.launcher), *args],
            check=False,
            capture_output=True,
            text=True,
            timeout=12,
            env={**os.environ, "PYTHON": sys.executable},
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout + result.stderr

    def test_lifecycle(self):
        self.assertIn("120 秒写入 5 人", self.command("config"))
        self.command("config", "--interval", "15", "--batch-size", "7")
        self.command("config", "--batch-size", "101", success=False)
        self.assertIn("--interval 15 --batch-size 7 --dry-run", self.command("dry-run"))
        self.assertIn("--once", self.command("once"))
        self.addCleanup(self.command, "stop")
        self.assertIn(f"bash {self.launcher} logs", self.command("start"))
        pid = self.pid.read_text()
        self.command("start")
        self.assertEqual(self.pid.read_text(), pid)
        self.command("once", success=False)
        self.command("config", "--interval", "30")
        self.assertIn("当前参数 --interval 15", self.command("status"))
        self.command("restart")
        self.assertIn("当前参数 --interval 30 --batch-size 7", self.command("status"))
        self.command("stop")
        self.assertIn("已停止", self.command("status"))

    def test_foreign_pid(self):
        self.command("status")
        self.pid.write_text(str(os.getpid()))
        self.assertIn("不属于", self.command("stop", success=False))
