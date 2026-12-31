import os
from contextlib import closing
from datetime import datetime, timedelta
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from personainsight.api.console import router
from personainsight.core.config import TZ
from personainsight.mcp.public import install
from personainsight.observability import mcp_calls as calls
from personainsight.observability.operations import Telemetry
from personainsight.repositories.database import connect, transaction
from personainsight.security.identity import require_admin
from personainsight.tools import registry


@skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires local openGauss")
class MonitorDatabaseTests(TestCase):
    def test_mcp_to_database(self):
        tenant = uuid4().hex
        self.addCleanup(self.clean, tenant)
        with patch.dict(
            os.environ,
            MEM0_TENANT=tenant,
            MCP_CLIENTS="[]",
            MCP_UID_ENABLED="1",
            MCP_MONITOR_ENABLED="1",
        ):
            app = FastAPI()
            install(app)
            app.add_middleware(Telemetry)
            with (
                TestClient(app, base_url="http://127.0.0.1:8000") as client,
                patch.object(
                    registry, "execute", return_value={"items": [{"text": "private"}]}
                ),
            ):
                response = client.post(
                    "/mcp",
                    headers={
                        "Accept": "application/json, text/event-stream",
                        "X-Persona-UID": "123",
                    },
                    json={
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {"name": "get_profile", "arguments": {}},
                    },
                )
                self.assertFalse(response.json()["result"]["isError"])
            with transaction() as cur:
                cur.execute(
                    f"SELECT uid,status,request_id FROM {calls.LOG} WHERE tenant_id=%s",
                    (tenant,),
                )
                self.assertEqual(
                    cur.fetchall(), [("123", "ok", response.headers["x-request-id"])]
                )
                cur.execute(
                    f"SELECT sum(calls) FROM {calls.HOURLY} WHERE tenant_id=%s",
                    (tenant,),
                )
                self.assertEqual(cur.fetchone()[0], 1)

    def test_batch_retry_tenant_pagination_retention(self):
        tenant = uuid4().hex
        self.addCleanup(self.clean, tenant)
        now = datetime.now(TZ)
        with patch.dict(os.environ, MEM0_TENANT=tenant), closing(connect()) as conn:
            batch = [
                (
                    uuid4().hex,
                    tenant,
                    now,
                    "998877",
                    "w123",
                    "agent",
                    "get_profile",
                    "ok",
                    12,
                    1,
                    None,
                    None,
                    None,
                    uuid4().hex,
                )
                for _ in range(21)
            ]
            calls.persist(conn, batch)
            calls.persist(conn, batch, True)
            calls.persist(
                conn,
                [
                    (
                        uuid4().hex,
                        tenant,
                        now,
                        "998877",
                        None,
                        "agent",
                        "get_profile",
                        "failed",
                        880,
                        None,
                        None,
                        None,
                        "failed",
                        "r",
                    )
                ],
            )
            calls.persist(
                conn, [(uuid4().hex, tenant, now - timedelta(days=40), *batch[0][3:])]
            )
            w = calls.Writer()
            w.conn = conn
            w.details = 30
            w.history = 365
            w.cleanup()
            app = FastAPI()
            app.include_router(router)
            c = TestClient(app)
            params = {"start": str(now.date()), "end": str(now.date())}

            def report(**kw):
                return c.get("/site/console/mcp-calls", params={**params, **kw})

            self.assertIn(report().status_code, (401, 403))
            app.dependency_overrides[require_admin] = lambda: True
            page = report().json()
            self.assertEqual(
                (page["total"], page["ok"], page["users"], page["p95"]), (22, 21, 1, 15)
            )
            self.assertTrue(page["more"])
            last = page["items"][-1]
            after = report(before=last["called_at"], key=last["id"]).json()
            self.assertEqual(len(after["items"]), 2)
            self.assertFalse(after["more"])
            self.assertEqual(
                report(q="w123", client="agent", status="ok").json()["total"], 21
            )
            self.assertEqual(report(q="998877").json()["total"], 22)
            self.assertEqual(
                report(start=str((now - timedelta(days=41)).date())).json()["total"], 23
            )
            with transaction() as cur:
                cur.execute(
                    f"SELECT count(*) FROM {calls.LOG} WHERE tenant_id=%s", (tenant,)
                )
                self.assertEqual(cur.fetchone()[0], 22)
            with patch.dict(os.environ, MEM0_TENANT=uuid4().hex):
                self.assertEqual(report().json()["total"], 0)

    def clean(self, tenant):
        with transaction() as cur:
            for table in (calls.LOG, calls.HOURLY):
                cur.execute(f"DELETE FROM {table} WHERE tenant_id=%s", (tenant,))
