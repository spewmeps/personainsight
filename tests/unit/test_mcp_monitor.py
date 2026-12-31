import asyncio
import json
import os
from time import time
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from personainsight.mcp.public import install
from personainsight.observability import mcp_calls as calls
from personainsight.tools import registry


class MonitorTests(TestCase):
    def test_transport_identity_and_privacy(self):
        key = uuid4().hex
        clients = [
            {
                "user": "123",
                "token": key,
                "dataset": "extended",
                "client_id": "test-agent",
            }
        ]
        app = FastAPI()
        with (
            patch.dict(
                os.environ,
                MCP_UID_ENABLED="1",
                MCP_CLIENTS=json.dumps(clients),
                MCP_W3ID_MAP='{"w456":"456"}',
            ),
            patch.object(calls.Writer, "run"),
        ):
            install(app)
            with (
                TestClient(app, base_url="http://127.0.0.1:8000") as c,
                patch.object(
                    registry, "execute", return_value={"text": "private"}
                ) as execute,
            ):

                def rpc(headers):
                    return c.post(
                        "/mcp",
                        headers={
                            "Accept": "application/json, text/event-stream",
                            **headers,
                        },
                        json={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": "tools/call",
                            "params": {"name": "get_profile", "arguments": {}},
                        },
                    )

                queue = calls.writer.queue
                token = {"Authorization": "Bearer " + key}
                self.assertEqual(
                    c.post(
                        "/api/v1/tools/get_profile", headers=token, json={}
                    ).status_code,
                    200,
                )
                self.assertTrue(queue.empty())
                self.assertEqual(
                    rpc({**token, "X-Persona-W3ID": "w456"}).status_code, 200
                )
                row = queue.get_nowait()
                self.assertEqual(
                    row[1:6], ("123", "w456", "test-agent", "get_profile", "ok")
                )
                self.assertNotIn("private", str(row))
                self.assertNotIn(key, str(row))
                self.assertEqual(rpc({"X-Persona-W3ID": "w456"}).status_code, 200)
                self.assertEqual(queue.get_nowait().uid, "456")
                self.assertEqual(
                    rpc(
                        {"X-Persona-W3ID": "w456", "Origin": "http://localhost"}
                    ).status_code,
                    403,
                )
                self.assertEqual(rpc({"X-Persona-W3ID": "unknown"}).status_code, 401)
                execute.side_effect = RuntimeError("secret")
                rpc({"X-Persona-UID": "789"})
                failed = queue.get_nowait()
                self.assertEqual(failed.status, "failed")
                self.assertNotIn("secret", str(failed))

    def test_overflow_and_disabled(self):
        with (
            patch.dict(os.environ, MCP_MONITOR_QUEUE="1"),
            patch.object(calls, "writer", calls.Writer()),
            patch.dict(calls.metrics, dropped=0),
        ):
            for _ in range(2):
                calls.record(
                    "query_user_data",
                    "123",
                    time(),
                    0.02,
                    "ok",
                    {"fields": ["text"]},
                    {"items": [{"text": "sensitive"}]},
                    None,
                )
            self.assertEqual(calls.metrics["dropped"], 1)
            self.assertEqual(calls.writer.queue.get_nowait()[6:10], (20, 1, 1, 1))
        with patch.dict(os.environ, MCP_MONITOR_ENABLED="0"), calls.monitoring():
            self.assertIsNone(calls.writer)

    def test_monitor_error_preserves_result(self):
        with (
            patch.object(calls, "record", side_effect=RuntimeError),
            patch.object(registry, "execute", return_value={"ok": True}),
        ):
            result = asyncio.run(
                registry.invoke(
                    "get_profile", {}, type("Site", (), {"uid": "123"})(), mcp=True
                )
            )
            self.assertEqual(result, {"ok": True})

    def test_failed_database_is_bounded(self):
        w = calls.Writer()
        with patch.object(calls, "writer", w):
            calls.record("get_profile", "1", time(), 0.01, "ok", {}, {}, None)
        w.stop.set()
        with (
            patch.object(calls, "connect", side_effect=RuntimeError),
            patch.dict(calls.metrics, errors=0, dropped=0),
        ):
            w.run()
            self.assertEqual(calls.metrics["errors"], 1)
            self.assertEqual(calls.metrics["dropped"], 1)
