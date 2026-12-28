"""Exercise startup configuration in clean processes without using real credentials."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]


class ResourcesTest(TestCase):
    def launch(self, dotenv, service="stack", **env):
        with TemporaryDirectory() as tmp:
            common = Path(tmp) / "personainsight/core"
            common.mkdir(parents=True)
            for module in ("config", "resources", "launch"):
                shutil.copy(
                    ROOT / f"personainsight-api/src/personainsight/core/{module}.py",
                    common,
                )
            (Path(tmp) / ".env").write_text(dotenv)
            return subprocess.run(
                [sys.executable, "-m", "personainsight.core.launch", service],
                env={
                    "PERSONA_ROOT": tmp,
                    "PYTHONPATH": tmp,
                    "PATH": os.environ["PATH"],
                    **env,
                },
                cwd=tmp,
                check=False,
                capture_output=True,
                text=True,
            )

    def test_file_and_process_precedence(self):
        result = self.launch(
            "MEM0_API_PORT=31000\nMEM0_DASHBOARD_PORT=31001\nMEM0_AUTO_API=0\n"
            "MEM0_AUTO_WORKER=0\nMEM0_DB_DSN='host=db password=hidden'\n",
            MEM0_API_PORT="31002",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("API_INTERNAL_URL=http://127.0.0.1:31002", result.stdout)
        self.assertIn("DASHBOARD_LOCAL_URL=http://127.0.0.1:31001", result.stdout)
        self.assertIn("START_DB=0", result.stdout)
        self.assertIn("START_WORKER=0", result.stdout)
        self.assertNotIn("hidden", result.stdout + result.stderr)

    def test_database_names(self):
        result = self.launch(
            "MEM0_DB_NAME=demo_db\nMEM0_DB_USER=reader\nMEM0_DB_SCHEMA=app_data\n"
            "MEM0_SPARK_SCHEMA=source_data\n",
            "db",
            MEM0_SPARK_SCHEMA="upstream",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            set(result.stdout.splitlines()),
            {
                "MEM0_DB_NAME=demo_db",
                "MEM0_DB_USER=reader",
                "MEM0_DB_SCHEMA=app_data",
                "MEM0_SPARK_SCHEMA=upstream",
                "MEM0_DB_PORT=25432",
            },
        )
        for key in (
            "MEM0_DB_NAME",
            "MEM0_DB_USER",
            "MEM0_DB_SCHEMA",
            "MEM0_SPARK_SCHEMA",
        ):
            result = self.launch(f"{key}=bad;sql", "db")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(key, result.stderr)

    def test_local_db_only(self):
        result = self.launch(
            "MEM0_AUTO_API=0\nMEM0_AUTO_WORKER=0\nMEM0_AUTO_DASHBOARD=0"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("START_DB=1", result.stdout)

    def test_remote_dashboard(self):
        result = self.launch("MEM0_SERVER_URL=https://api.example.org/\n", "dashboard")
        self.assertEqual(result.returncode, 0)
        self.assertIn("API_INTERNAL_URL=https://api.example.org\n", result.stdout)

    def test_invalid_settings_fail_before_start(self):
        for value in (
            "MEM0_API_PORT=65536",
            "MEM0_API_PORT=25433",
            "MEM0_AUTO_DB=maybe",
            "MEM0_SERVER_URL=https://api.example.org",
            "MEM0_DASHBOARD_PORT=28888",
        ):
            with self.subTest(value=value):
                result = self.launch(value)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("缺少配置 LLM", result.stderr)
                self.assertFalse(result.stdout)
