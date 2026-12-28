"""Offline compatibility checks for the local example commands."""

import json
import os
import shutil
import subprocess
import sys
import sysconfig
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from personainsight.core.config import DEMO_DATASETS

from example import backend
from example.cli import MENU, input_path
from example.question_agent.agent import articles_from


class ExampleTests(unittest.TestCase):
    def test_conda_launcher_without_editable_install(self):
        # -S skips editable .pth files. Supply only third-party packages.
        with TemporaryDirectory() as prefix:
            python = Path(prefix) / "bin/python"
            python.parent.mkdir()
            python.write_text('#!/bin/sh\nexec "$TEST_PYTHON" -S "$@"\n')
            python.chmod(0o755)
            env = dict(
                os.environ,
                PYTHON="",
                VIRTUAL_ENV="",
                CONDA_PREFIX=prefix,
                CONDA_DEFAULT_ENV="deepinsight",
                TEST_PYTHON=sys.executable,
                PYTHONPATH=sysconfig.get_path("purelib"),
            )
            # Exercise the Conda fallback in a checkout without a project venv.
            root = Path(__file__).resolve().parents[2]
            checkout = Path(prefix) / "checkout"
            (checkout / "scripts").mkdir(parents=True)
            shutil.copy2(root / "scripts/run_example.sh", checkout / "scripts")
            for name in ("example", "personainsight-api"):
                (checkout / name).symlink_to(root / name, target_is_directory=True)
            menu = subprocess.check_output(
                ["bash", "example/run_demo.sh", "list"],
                cwd=checkout,
                env=env,
                text=True,
            )
            self.assertIn("01 " + MENU[0], menu)

    def test_original_inputs(self):
        self.assertEqual(len(MENU), 10)
        for name in ("events.json", "message.json", "question_articles.json"):
            path = input_path("fixtures/" + name)
            self.assertEqual(path, DEMO_DATASETS / "fixtures" / name)
            self.assertTrue(path.is_file())
        self.assertEqual(len(articles_from(json.loads(path.read_text()))), 5)
        for uid in ("100001", "100002"):
            data = json.loads(input_path(f"user_data/{uid}.json").read_text())
            self.assertEqual(data["user_id"], uid)

    def test_caller_file_takes_priority(self):
        with patch.object(Path, "exists", return_value=True):
            self.assertEqual(
                input_path("fixtures/events.json"), Path("fixtures/events.json")
            )


class BackendCredentialTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.state = root / "compose/state"
        self.state.mkdir(parents=True)
        (self.state / "server.key").write_text("compose-test-key")
        self.enterContext(patch.object(backend, "RUNTIME", root))
        self.enterContext(patch.dict(os.environ, MEM0_SERVER_KEY="", MEM0_DB_DSN=""))
        self.enterContext(patch.object(backend.resources, "API_PORT", 31111))
        self.enterContext(
            patch.object(backend.resources, "SERVER_URL", "http://127.0.0.1:31111")
        )
        self.docker = self.enterContext(patch.object(backend, "_docker"))

    def test_running_local_backend(self):
        self.docker.side_effect = [
            "abc",
            f'{self.state}\n[{{"HostPort":"31111","HostIp":"127.0.0.1"}}]',
        ]
        backend.configure_backend()
        self.assertEqual(os.environ["MEM0_SERVER_KEY"], "compose-test-key")

    def test_ignore_unrelated_backend_or_stale_state(self):
        for mount, port in [(self.state, "38888"), ("/other", "31111")]:
            self.docker.side_effect = [
                "abc",
                f'{mount}\n[{{"HostPort":"{port}","HostIp":"127.0.0.1"}}]',
            ]
            backend.configure_backend()
            self.assertFalse(os.environ["MEM0_SERVER_KEY"])
        self.docker.side_effect = FileNotFoundError()
        backend.configure_backend()
        self.assertFalse(os.environ["MEM0_SERVER_KEY"])

    def test_explicit_key_remote_api_and_external_database(self):
        with patch.dict(os.environ, MEM0_SERVER_KEY="explicit"):
            backend.configure_backend()
            self.assertEqual(os.environ["MEM0_SERVER_KEY"], "explicit")
        with patch.object(backend.resources, "SERVER_URL", "https://remote.invalid"):
            backend.configure_backend()
        with patch.dict(os.environ, MEM0_DB_DSN="host=other"):
            backend.configure_backend()
        self.docker.assert_not_called()


class DiagnosticTests(unittest.TestCase):
    def test_sasl_error_does_not_expose_dsn(self):
        from io import StringIO

        import psycopg2

        from example.cli import run

        for dsn in (
            "postgresql://app:secret-value@db.example:8000/demo",
            "host=db.example port=8000 user=app password=secret-value",
            "malformed secret-value",
        ):
            with (
                self.subTest(dsn=dsn),
                patch.dict(os.environ, MEM0_DB_DSN=dsn, MEM0_DB_DRIVER="psycopg2"),
                patch.object(sys, "argv", ["example", "check-db", "--debug"]),
                patch("sys.stderr", new_callable=StringIO) as log,
                patch("example.cli.configure") as models,
                patch(
                    "example.diagnostics.connect",
                    side_effect=psycopg2.OperationalError(
                        "none of the server's SASL authentication mechanisms are supported "
                        + dsn
                    ),
                ),
                self.assertRaises(SystemExit) as failure,
            ):
                run({"MEM0_DB_DSN"})
            self.assertEqual(failure.exception.code, 1)
            text = log.getvalue()
            models.assert_not_called()
            self.assertIn("进程环境变量", text)
            self.assertIn("SASL 认证协商失败", text)
            self.assertIn("diagnostics.py", text)
            self.assertNotIn("secret-value", text)
            if "db.example" in dsn:
                self.assertIn("db.example", text)
                self.assertIn("8000", text)

    def test_debug_flag_precedence(self):
        from io import StringIO

        from example.cli import run

        for args, enabled in [([], True), (["--no-debug"], False)]:
            with (
                patch.dict(os.environ, MEM0_DEMO_DEBUG="1"),
                patch.object(sys, "argv", ["example", "list", *args]),
                patch("sys.stderr", new_callable=StringIO) as log,
                patch("sys.stdout", new_callable=StringIO) as output,
            ):
                run()
            self.assertEqual("[debug" in log.getvalue(), enabled)
            self.assertNotIn("[debug", output.getvalue())


class DemoCommandsTests(unittest.TestCase):
    def test_delete_is_preview_without_site_or_ddl(self):
        from io import StringIO

        from example import cli

        with (
            patch.dict(cli.ACCOUNTS, zhang="100001"),
            patch.object(sys, "argv", ["example", "delete-demo"]),
            patch.object(cli, "Site") as site,
            patch.object(cli, "ensure_demo_tables") as ensure,
            patch.object(cli, "configure") as configure,
            patch.object(cli.demo_data, "remove", return_value=7) as remove,
            patch("sys.stderr", new_callable=StringIO) as output,
        ):
            cli.run()
        self.assertEqual(remove.call_args.args[1:4], ("100001", True, False))
        self.assertIn("预览", output.getvalue())
        site.assert_not_called()
        ensure.assert_not_called()
        configure.assert_not_called()

    def test_seed_without_model_or_service(self):
        from io import StringIO

        from example import cli

        with (
            patch.dict(cli.ACCOUNTS, yi="100002"),
            patch.object(
                sys,
                "argv",
                ["example", "seed-demo", "--user", "yi", "--dataset", "baseline"],
            ),
            patch.object(cli, "LocalStore") as store,
            patch.object(cli, "ensure_demo_tables") as ensure,
            patch.object(cli, "configure") as configure,
            patch("sys.stderr", new_callable=StringIO),
        ):
            cli.run()
        configure.assert_not_called()
        ensure.assert_called_once()
        self.assertFalse(store.call_args.kwargs["extended"])
        self.assertTrue(store.call_args.kwargs["restore_demo"])
        store.return_value.db.close.assert_called_once()
