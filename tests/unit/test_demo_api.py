"""Demo API checks without a database or a running Mem0 service."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import httpx

from example import api_start as api
from example import cli


class DemoApiTests(TestCase):
    def setUp(self):
        self.messages = []
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(
            patch.multiple(
                api,
                RUNTIME=root,
                API_HOST="127.0.0.1",
                API_PORT=28888,
                SERVER_URL="http://127.0.0.1:28888",
            )
        )
        self.start = self.enterContext(patch.object(api, "_start"))
        self.start.return_value.poll.return_value = None
        self.enterContext(patch.object(api.time, "sleep"))

    def test_reuse(self):
        with patch.object(
            httpx.Client,
            "get",
            side_effect=[
                httpx.Response(200, json={"status": "ok"}),
                httpx.Response(200, json={"status": "ready"}),
            ],
        ) as get:
            api.ensure_api(self.messages.append)
        self.assertEqual([c.args[0] for c in get.call_args_list], ["/health", "/ready"])
        self.assertIn("复用", self.messages[-1])
        self.start.assert_not_called()

    def test_refresh_replaces_legacy_and_outdated_processes(self):
        for old in ("", "outdated"):
            with (
                self.subTest(old=old),
                patch.object(api, "_report_version", return_value=("new", old)),
                patch.object(api, "_managed_signature", return_value=old),
                patch.object(api, "_stop_local_api") as stop,
                patch.object(api, "_probe", side_effect=["未监听", "就绪"]),
            ):
                self.start.reset_mock()
                api.ensure_api(self.messages.append, refresh=True)
                stop.assert_called_once()
                self.start.assert_called_once()

    def test_refresh_reuses_current_or_unmanaged_api(self):
        for actual in ("new", None):
            with (
                self.subTest(actual=actual),
                patch.object(api, "_report_version", return_value=("new", actual)),
                patch.object(api, "_stop_local_api") as stop,
                patch.object(api, "_probe", return_value="就绪"),
            ):
                api.ensure_api(self.messages.append, refresh=True)
                stop.assert_not_called()
                self.start.assert_not_called()

    def test_refresh_rechecks_version_under_lock(self):
        with (
            patch.object(api, "_report_version", return_value=("new", "old")),
            patch.object(api, "_managed_signature", return_value="new"),
            patch.object(api, "_stop_local_api") as stop,
            patch.object(api, "_probe", return_value="就绪"),
        ):
            api.ensure_api(self.messages.append, refresh=True)
            stop.assert_not_called()
            self.start.assert_not_called()

    def test_signature_uses_file_content(self):
        with patch.object(api, "ROOT", api.RUNTIME):
            config = api.RUNTIME / "config/memory/observations.yaml"
            config.parent.mkdir(parents=True)
            config.write_text("old")
            before = api._signature()
            config.touch()
            self.assertEqual(before, api._signature())
            config.write_text("new")
            self.assertNotEqual(before, api._signature())
            config.write_text("old")
            code = api.RUNTIME / "example/api.py"
            code.parent.mkdir()
            code.write_text("pass")
            self.assertNotEqual(before, api._signature())
            code.unlink()
            self.assertEqual(before, api._signature())

    def test_check_does_not_initialize_database_or_restart(self):
        with (
            patch.object(sys, "argv", ["example", "check-api"]),
            patch.object(cli, "ensure_demo_tables") as tables,
            patch.object(api, "_report_version", return_value=("new", "old")),
            patch.object(api, "_probe", return_value="就绪"),
            patch("builtins.print"),
            self.assertRaises(SystemExit) as caught,
        ):
            cli.main(cli.Diagnostics(()))
        self.assertEqual(caught.exception.code, 1)
        tables.assert_not_called()
        self.start.assert_not_called()

    def test_start_and_wait(self):
        with patch.object(
            api, "_probe", side_effect=["未监听", "未监听", "等待就绪", "就绪"]
        ):
            api.ensure_api(self.messages.append)
        self.start.assert_called_once()
        self.assertIn("已自动启动", self.messages[-1])

    def test_deploy_stop_does_not_restart(self):
        with (
            patch.object(api, "_stop_local_api") as stop,
            patch.object(api, "_probe", return_value="未监听"),
        ):
            api.stop_api(self.messages.append)
        stop.assert_called_once()
        self.start.assert_not_called()

    def test_deploy_stop_refuses_unmanaged_api(self):
        with (
            patch.object(api, "_probe", return_value="就绪"),
            self.assertRaisesRegex(RuntimeError, "端口仍被占用"),
        ):
            api.stop_api(self.messages.append)

    def test_restart_stops_before_start(self):
        with (
            patch.object(api, "_stop_local_api") as stop,
            patch.object(api, "_probe", side_effect=["未监听", "就绪"]),
        ):
            api.ensure_api(self.messages.append, restart=True)
        stop.assert_called_once()
        self.start.assert_called_once()

    def test_restart_refuses_external_service(self):
        with (
            patch.object(api, "_probe", return_value="就绪"),
            self.assertRaisesRegex(RuntimeError, "原启动方式"),
        ):
            api.ensure_api(self.messages.append, restart=True)
        self.start.assert_not_called()

    def test_restart_refuses_unrelated_pid(self):
        (api.RUNTIME / "mem0.pid").write_text(str(api.os.getpid()))
        with (
            patch.object(api.os, "kill") as kill,
            self.assertRaisesRegex(RuntimeError, "拒绝重启"),
        ):
            api.ensure_api(self.messages.append, restart=True)
        kill.assert_not_called()
        self.start.assert_not_called()

    def test_concurrent_start(self):
        with patch.object(api, "_probe", side_effect=["未监听", "就绪"]):
            api.ensure_api(self.messages.append)
        self.start.assert_not_called()

    def test_wrong_service(self):
        with (
            patch.object(
                httpx.Client, "get", return_value=httpx.Response(200, text="unrelated")
            ),
            self.assertRaisesRegex(RuntimeError, "端口"),
        ):
            api.ensure_api(self.messages.append)
        self.start.assert_not_called()

    def test_remote_down(self):
        with (
            patch.object(api, "SERVER_URL", "https://remote.invalid"),
            patch.object(api, "_probe", return_value="未监听"),
            self.assertRaisesRegex(RuntimeError, "后端服务"),
        ):
            api.ensure_api(self.messages.append)
        self.start.assert_not_called()

    def test_exit_before_ready(self):
        self.start.return_value.poll.return_value = 1
        with (
            patch.object(api, "_probe", return_value="未监听"),
            self.assertRaisesRegex(RuntimeError, "mem0.log"),
        ):
            api.ensure_api(self.messages.append)

    def test_failed_check_prevents_seeding(self):
        with (
            patch.dict(cli.ACCOUNTS, zhang="100001"),
            patch.object(sys, "argv", ["example", "01"]),
            patch.dict("os.environ", MEM0_SERVER_URL="http://remote.invalid"),
            patch.object(cli, "configure"),
            patch.object(cli, "configure_backend"),
            patch.object(cli, "ensure_demo_tables"),
            patch.object(
                cli, "ensure_api", side_effect=RuntimeError("API unavailable")
            ),
            patch.object(cli, "Site") as site,
            self.assertRaisesRegex(RuntimeError, "API unavailable"),
        ):
            cli.main(cli.Diagnostics(()))
        site.assert_not_called()

    def test_api_only_never_seeds(self):
        with (
            patch.object(sys, "argv", ["example", "start-api", "--debug", "--restart"]),
            patch.object(cli, "configure"),
            patch.object(cli, "configure_backend"),
            patch.object(cli, "ensure_demo_tables") as tables,
            patch.object(cli, "ensure_api") as ensure,
            patch.object(cli, "bootstrap_admin") as bootstrap,
            patch.object(cli, "Site") as site,
            patch.object(cli.Diagnostics, "describe"),
        ):
            cli.main(cli.Diagnostics(()))
        tables.assert_called_once()
        self.assertTrue(tables.call_args.kwargs["upgrade_v4"])
        ensure.assert_called_once()
        bootstrap.assert_called_once()
        self.assertTrue(ensure.call_args.kwargs["debug"])
        self.assertTrue(ensure.call_args.kwargs["refresh"])
        self.assertTrue(ensure.call_args.kwargs["restart"])
        site.assert_not_called()

    def test_relay_only_current_stages(self):
        log = api.RUNTIME / "mem0.log"
        log.write_bytes(b"[demo-api] old\n")
        offset = log.stat().st_size
        with log.open("ab") as stream:
            stream.write(
                b"private exception details\n[demo-api] loading\n[demo-api] par"
            )
        offset = api._relay(offset, self.messages.append)
        with log.open("ab") as stream:
            stream.write(b"tial\n")
        api._relay(offset, self.messages.append)
        self.assertEqual(self.messages, ["[demo-api] loading", "[demo-api] partial"])

    def test_local_demo_does_not_require_http(self):
        with (
            patch.dict(cli.ACCOUNTS, zhang="100001"),
            patch.dict("os.environ", MEM0_SERVER_URL=""),
            patch.object(sys, "argv", ["example", "01"]),
            patch.object(cli, "configure"),
            patch.object(cli, "configure_backend") as backend,
            patch.object(cli, "ensure_demo_tables"),
            patch.object(cli, "ensure_api") as api_check,
            patch.object(cli, "Site"),
            patch.object(cli, "execute", return_value={}) as execute,
        ):
            cli.main(cli.Diagnostics(()))
        execute.assert_called_once()
        api_check.assert_not_called()
        backend.assert_not_called()
