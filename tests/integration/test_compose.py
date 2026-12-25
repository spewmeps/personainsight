"""Render Compose with synthetic credentials, without starting Docker services."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

ROOT = Path(__file__).resolve().parents[2]


@skipUnless(shutil.which("docker"), "requires Docker Compose")
class ComposeTests(TestCase):
    def render(self, *overlays):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "docker", root / "docker")
            (root / ".env").write_text(
                "LLM_API_KEY=test-only\nMEM0_DB_DSN=host=testdb\n"
                "MEM0_API_PORT=31001\nMEM0_DASHBOARD_PORT=31002\n"
                "PERSONA_VERSION=test\nPERSONA_DEV_RELOAD=0\n"
                "PERSONA_LOG_MAX_FILES=9\nPERSONA_HEALTH_RETRIES=7\n"
                "NEW_BACKEND_SETTING=from-file\n"
            )
            args = [
                "docker",
                "compose",
                "--env-file",
                ".env",
                "-f",
                "docker/compose.yaml",
            ]
            for overlay in overlays:
                args.extend(["-f", f"docker/compose.{overlay}.yaml"])
            result = subprocess.run(
                [*args, "config", "--format", "json"],
                cwd=root,
                env={"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]},
                check=True,
                capture_output=True,
                text=True,
            )
            return root, json.loads(result.stdout)["services"]

    def test_runtime_settings(self):
        root, services = self.render()
        self.assertEqual(set(services), {"backend", "dashboard"})
        backend = services["backend"]
        dashboard = services["dashboard"]
        self.assertEqual(backend["build"]["context"], str(root))
        self.assertEqual(backend["image"], "personainsight-backend:test")
        self.assertEqual(backend["ports"][0]["published"], "31001")
        self.assertEqual(dashboard["ports"][0]["published"], "31002")
        self.assertEqual(backend["logging"]["options"]["max-file"], "9")
        self.assertEqual(backend["healthcheck"]["retries"], 7)
        for key, value in {
            "NEW_BACKEND_SETTING": "from-file",
            "LLM_API_KEY": "test-only",
            "MEM0_DB_DSN": "host=testdb",
        }.items():
            self.assertEqual(backend["environment"][key], value)
            self.assertNotIn(key, dashboard["environment"])
        self.assertNotIn(
            "/app/personainsight-api/src", [v["target"] for v in backend["volumes"]]
        )

    def test_dev_source_mount(self):
        root, services = self.render("dev")
        backend = services["backend"]
        volumes = {v["target"]: v for v in backend["volumes"]}
        source = volumes["/app/personainsight-api/src"]
        self.assertEqual(source["source"], str(root / "personainsight-api/src"))
        self.assertTrue(source["read_only"])
        self.assertEqual(volumes["/app/db/init"]["source"], str(root / "db/init"))
        self.assertTrue(volumes["/app/db/init"]["read_only"])
        self.assertIn("/app/.runtime", volumes)
        self.assertEqual(backend["environment"]["PERSONA_DEV_RELOAD"], "0")
        self.assertEqual(backend["command"], ["python", "/app/dev_reload.py"])
