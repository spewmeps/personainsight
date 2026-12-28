"""Verify real MCP HTTP framing and the database lease boundary offline."""

import json
import os
from time import time
from unittest import TestCase, skipUnless
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from personainsight.mcp import public
from personainsight.repositories.database import transaction
from personainsight.tools.registry import MCP_TOOLS
from personainsight.workers import backlog, policy
from personainsight.workers.dispatch import Dispatcher, Resources, recover

from example.stream import router


class PublicTests(TestCase):
    def test_clients(self):
        clients = [
            {"token": uuid4().hex, "user": user, "dataset": "extended"}
            for user in ("zhang", "yi")
        ]
        app = FastAPI()
        with patch.dict(os.environ, MCP_CLIENTS=json.dumps(clients)):
            public.install(app, extra_router=router)
        with TestClient(app, base_url="http://127.0.0.1:8000") as c:
            self.assertEqual(c.post("/mcp").status_code, 401)
            self.assertEqual(c.post("/v1/ask").status_code, 401)
            for client in clients:
                headers = {
                    "Authorization": "Bearer " + client["token"],
                    "Accept": "application/json, text/event-stream",
                }

                def rpc(method, params, headers=headers):
                    response = c.post(
                        "/mcp",
                        headers=headers,
                        json={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": method,
                            "params": params,
                        },
                    )
                    self.assertEqual(response.status_code, 200, response.text)
                    return response.json()["result"]

                names = {t["name"] for t in rpc("tools/list", {})["tools"]}
                self.assertEqual(names, MCP_TOOLS)
                with (
                    patch(
                        "personainsight.tools.registry.Site", return_value=MagicMock()
                    ) as site,
                    patch(
                        "personainsight.engine.retrieval.retrieve",
                        return_value={"count": 3},
                    ),
                ):
                    result = rpc(
                        "tools/call",
                        {
                            "name": "query_user_data",
                            "arguments": {
                                "filters": {"knowledge_level": "fact"},
                                "limit": 0,
                            },
                        },
                    )
                    self.assertFalse(result.get("isError"), result)
                    self.assertEqual(
                        json.loads(result["content"][0]["text"])["count"], 3
                    )
                    site.assert_called_once_with(client["user"], "extended")
                self.assertEqual(
                    c.post(
                        "/v1/ask",
                        headers=headers,
                        json={"question": "test", "user": "yi"},
                    ).status_code,
                    422,
                )
                self.assertEqual(
                    c.post(
                        "/mcp", headers={**headers, "Host": "unknown.invalid"}, json={}
                    ).status_code,
                    421,
                )

    def test_duplicate_keys_are_rejected(self):
        entry = {"token": uuid4().hex, "user": "yi", "dataset": "baseline"}
        with (
            patch.dict(os.environ, MCP_CLIENTS=json.dumps([entry, entry])),
            self.assertRaises(ValueError),
        ):
            public.identities()


@skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
class LeaseTests(TestCase):
    def test_expiry_and_stale_completion(self):
        tenant = uuid4().hex
        p = policy.load()
        now = int(time())
        with transaction() as c, Resources() as res:
            c.execute("SAVEPOINT lease_test")
            first, second = (Dispatcher(tenant, p, res) for _ in range(2))
            try:
                key = backlog.prefix(tenant, "baseline") + "100001"
                backlog.enqueue(
                    c, tenant, p, [(key, "baseline", -1, "local", now, now, "a")], now
                )
                (old,) = first.claim(c, now)
                recover(c, tenant, now + 1)
                self.assertFalse(second.claim(c, now + 1))
                later = now + first.ttl + 1
                recover(c, tenant, later)
                (new,) = second.claim(c, later)
                first.finish(old, {"state": "succeeded"}, later)
                c.execute(
                    "SELECT execution_id FROM spark_persona_core_schedule_lease WHERE owner_id=%s",
                    (key,),
                )
                self.assertEqual(c.fetchone()[0], new.run)
                second.finish(new, {"state": "succeeded"}, later + 1)
                c.execute(
                    "SELECT 1 FROM spark_persona_core_schedule_queue WHERE owner_id=%s",
                    (key,),
                )
                self.assertIsNone(c.fetchone())
            finally:
                first.pool.shutdown()
                second.pool.shutdown()
                c.execute("ROLLBACK TO lease_test")
