"""Transport parity, least privilege and versioned source changes."""

import json
import os
from contextlib import closing
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from personainsight.mcp.public import install
from personainsight.services.site import Site
from personainsight.tools import memory, registry


class ToolTests(TestCase):
    def test_grants(self):
        tokens = [uuid4().hex for _ in range(2)]
        clients = [
            {"token": key, "user": "100001", "dataset": "extended", "tools": [tool]}
            for key, tool in zip(tokens, ("get_profile", "delete_memory"), strict=True)
        ]
        app = FastAPI()
        with patch.dict(os.environ, MCP_CLIENTS=json.dumps(clients)):
            install(app)
        with TestClient(app, base_url="http://127.0.0.1:8000") as client:
            path = "/api/v1/tools"
            self.assertEqual(client.get(path).status_code, 401)
            self.assertEqual(client.post("/v1/ask").status_code, 404)
            for entry in clients:
                headers = {
                    "Authorization": "Bearer " + entry["token"],
                    "Accept": "application/json, text/event-stream",
                }
                names = client.get(path, headers=headers).json()["tools"]
                self.assertEqual([t["name"] for t in names], entry["tools"])

                def rpc(method, params, headers=headers):
                    return client.post(
                        "/mcp",
                        headers=headers,
                        json={
                            "jsonrpc": "2.0",
                            "id": 1,
                            "method": method,
                            "params": params,
                        },
                    ).json()["result"]

                self.assertEqual(
                    [t["name"] for t in rpc("tools/list", {})["tools"]],
                    [name for name in entry["tools"] if name in registry.MCP_TOOLS],
                )
                if "delete_memory" in entry["tools"]:
                    with patch.object(registry, "execute") as execute:
                        result = rpc(
                            "tools/call",
                            {
                                "name": "delete_memory",
                                "arguments": {"document_id": "chat:s:m", "version": 2},
                            },
                        )
                        self.assertTrue(result["isError"])
                        execute.assert_not_called()
                denied = (
                    "delete_memory"
                    if "get_profile" in entry["tools"]
                    else "get_profile"
                )
                self.assertEqual(
                    client.post(
                        path + "/" + denied, headers=headers, json={}
                    ).status_code,
                    403,
                )
                self.assertTrue(
                    rpc("tools/call", {"name": denied, "arguments": {}})["isError"]
                )
                self.assertEqual(
                    client.post(
                        path + "/" + entry["tools"][0],
                        headers=headers,
                        json={"user": "yi"},
                    ).status_code,
                    422,
                )
                if "get_profile" in entry["tools"]:
                    with patch.object(registry, "Site") as site:
                        site.return_value.profiles.return_value = {"role": "test"}
                        self.assertEqual(
                            client.post(
                                path + "/get_profile", headers=headers, json={}
                            ).json(),
                            {"role": "test"},
                        )
                        site.assert_called_once_with("100001", "extended")

    def test_no_implicit_production_clients(self):
        with (
            patch.dict(os.environ, MCP_CLIENTS=""),
            patch("personainsight.mcp.auth.ACCOUNTS", {}),
        ):
            self.assertEqual(registry.allowed.get(), frozenset())
            from personainsight.mcp.auth import identities

            self.assertEqual(identities(), [])

    @skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires local openGauss")
    def test_chat_versions(self):
        with patch.dict(os.environ, MEM0_TENANT="tool-test-" + uuid4().hex):
            site = Site("zhang", "extended")
            with closing(site.engine), closing(site.db):
                try:
                    message = memory.Message(
                        session_id="session",
                        message_id="msg",
                        content="第一版",
                        occurred_at="2026-12-21T10:00:00+08:00",
                        consent=True,
                    )
                    created = memory.add_memory(site, message)
                    self.assertEqual(created["accepted"], 1)
                    self.assertEqual(memory.add_memory(site, message)["duplicates"], 1)
                    memory.update_memory(
                        site, message.model_copy(update={"content": "第二版"}), 2
                    )
                    key = created["document_id"]
                    self.assertEqual(site.document(key)["content"], "第二版")
                    with self.assertRaises(ValueError):
                        memory.delete_memory(site, "profile:P01:v1", 3)
                    memory.delete_memory(site, key, 3)
                    self.assertNotIn(key, site.visible())
                finally:
                    for table in (
                        "spark_persona_core_sync_source_state",
                        "spark_persona_core_source_change_log",
                        "spark_persona_core_sync_pending_user",
                        "spark_persona_core_source_record",
                        "spark_persona_core_sync_user_state",
                        "spark_persona_core_source_revision",
                    ):
                        site.execute(
                            f"DELETE FROM {table} WHERE owner_id=%s", (site.owner,)
                        )
