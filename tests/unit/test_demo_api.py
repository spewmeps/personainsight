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

    def test_start_and_wait(self):
        with patch.object(
            api, "_probe", side_effect=["未监听", "未监听", "等待就绪", "就绪"]
        ):
            api.ensure_api(self.messages.append)
        self.start.assert_called_once()
        self.assertIn("已自动启动", self.messages[-1])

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
