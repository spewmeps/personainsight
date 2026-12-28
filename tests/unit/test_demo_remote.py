"""Offline protocol tests using the real MCP and HTTP ASGI routes."""

import json
import os
import sys
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi import FastAPI
from personainsight.mcp.public import install
from personainsight.tools import registry

from example.agent.runtime import Run
from example.cli import run

GUIDE = """1|分块预填充如何影响首字延迟？|对比连续批处理的实验结果，可以判断生成间隔和延迟之间的取舍。
2|推测解码何时减少草稿长度？|文章比较动态方案的加速比，可以判断置信度变化带来的计算开销。
3|路由怎样兼顾前缀缓存与负载均衡？|对比多副本推理服务的吞吐量，可以帮助选择请求分配策略。
4|静态图捕获何时回退到即时执行？|文章分析了资源消耗和捕获尺寸之间的关系，便于评估部署成本。
5|推理代理和引擎的首字延迟为何不同？|从排队耗时与链路追踪的对比，可以区分组件内部处理与等待。"""


class RemoteDemoTests(TestCase):
    def setUp(self):
        self.config = Path(self.enterContext(TemporaryDirectory())) / "remote.toml"
        self.config.write_text('tool_mode = "mcp"\n')
        token = uuid4().hex
        self.enterContext(
            patch.dict(
                os.environ,
                PERSONA_TOKEN=token,
                PERSONA_URL="http://127.0.0.1:28888",
                MCP_CLIENTS=json.dumps(
                    [{"token": token, "user": "100001", "dataset": "extended"}]
                ),
            )
        )
        self.app = FastAPI()
        install(self.app)
        self.requests = []

        async def record(request):
            self.requests.append(request.url.path)

        client = httpx.AsyncClient
        self.client = client
        self.enterContext(
            patch(
                "example.remote.httpx.AsyncClient",
                side_effect=lambda **kw: client(
                    transport=httpx.ASGITransport(app=self.app),
                    event_hooks={"request": [record]},
                    **kw,
                ),
            )
        )
        site = self.enterContext(patch.object(registry, "Site")).return_value
        self.site = site
        site.uid = "100001"
        site.dataset = "extended"
        site.now = datetime.now(UTC)
        site.get.return_value = True
        site.manifest.return_value = {"version": "v1"}
        site.profiles.return_value = {"interests": {"text": "推理", "refs": ["a"]}}
        self.retrieve = self.enterContext(
            patch(
                "personainsight.engine.retrieval.retrieve",
                return_value={"version": "v1", "items": [{"refs": ["a"]}]},
            )
        )
        self.enterContext(
            patch(
                "example.cli.ensure_demo_tables", side_effect=AssertionError("local DB")
            )
        )
        self.enterContext(
            patch("example.cli.Site", side_effect=AssertionError("local Site"))
        )

    def cli(self, *args):
        # Run ASGI lifespan in the same event loop as the CLI client.
        from example.cli import remote_execute

        async def dispatch(a):
            async with self.app.router.lifespan_context(self.app):
                return await remote_execute(a)

        with (
            patch.object(
                sys, "argv", ["example", "--mcp-config", str(self.config), *args]
            ),
            patch("sys.stdout", new_callable=StringIO) as out,
            patch("example.cli.remote_execute", dispatch),
        ):
            run()
            return json.loads(out.getvalue())

    def test_mcp_from_config(self):
        self.assertEqual(self.cli("profile")["interests"]["text"], "推理")
        self.assertEqual(set(self.requests), {"/mcp"})

    def guide_requests(self, replies):
        requests = []

        def respond(request):
            messages = json.loads(request.content)["messages"]
            requests.append(
                (messages[0]["content"], json.loads(messages[1]["content"]))
            )
            data = {"choices": [{"delta": {"content": next(replies)}}]}
            return httpx.Response(
                200, text=f"data: {json.dumps(data)}\n\ndata: [DONE]\n"
            )

        endpoint = self.enterContext(
            patch("example.question_agent.agent.endpoint")
        ).return_value
        endpoint.model = "test"
        endpoint.headers = {}
        endpoint.chat_url = "https://test.invalid/chat/completions"
        transport = self.enterContext(patch("example.question_agent.agent.httpx"))
        transport.HTTPError = httpx.HTTPError
        transport.AsyncClient.side_effect = lambda **kwargs: self.client(
            transport=httpx.MockTransport(respond)
        )
        self.enterContext(patch("example.cli.configure"))
        self.enterContext(
            patch("example.agent.runtime.model", side_effect=AssertionError("planner"))
        )
        return requests

    def test_guide_passes_whole_profile_without_planning(self):
        from example.cli import MENU

        self.site.profiles.return_value = {
            "interests": {"text": "基础模型评测、智能体系统", "refs": ["a"]},
            "identity_expertise": {"text": "研究组（工号 100001）", "refs": ["b"]},
        }
        requests = self.guide_requests(iter([GUIDE]))
        result = self.cli("10", "--json")
        self.site.profiles.assert_called_once()
        self.retrieve.assert_not_called()
        prompt, data = requests[0]
        self.assertIn("尽量不要调用工具", prompt)
        self.assertEqual(data["question"], MENU[-1])
        self.assertEqual(len(data["articles"]), 5)
        self.assertEqual(
            data["profile"],
            {
                "interests": "基础模型评测、智能体系统",
                "identity_expertise": "研究组（工号 [已隐藏]）",
            },
        )
        self.assertEqual(result["call_stats"]["context_model_calls"], 0)
        self.assertEqual(result["call_stats"]["tool_calls"], 1)
        self.assertEqual(len(result["questions"]), 5)

    def test_guide_supplement_once_across_retries(self):
        self.retrieve.return_value = {
            "version": "v1",
            "items": [{"text": "正在评估推理延迟", "refs": ["a"]}],
        }
        requests = self.guide_requests(iter(["补查|current_focus\n"] * 3 + [GUIDE]))
        result = self.cli("questions", "--json", "--tool-mode", "direct")
        self.assertEqual(self.requests.count("/api/v1/tools/get_profile"), 1)
        self.retrieve.assert_called_once()
        filters = self.retrieve.call_args.args[1]
        self.assertEqual(filters.knowledge_level, "observation")
        self.assertEqual(filters.status, "active")
        self.assertIn("当前任务", filters.IN["observation_direction"])
        for prompt, data in requests[1:]:
            self.assertIn("禁止调用工具", prompt)
            self.assertEqual(
                data["supplement"], {"current_focus": ["正在评估推理延迟"]}
            )
        self.assertEqual(result["call_stats"]["supplement_calls"], 1)
        self.assertEqual(result["call_stats"]["guide_model_calls"], 4)

    def test_guide_disabled_no_personal_data(self):
        self.site.get.return_value = False
        requests = self.guide_requests(iter(["补查|current_focus", GUIDE]))
        self.cli("10", "--json")
        self.site.profiles.assert_not_called()
        self.retrieve.assert_not_called()
        self.assertEqual(requests[0][1]["profile"], {})

    def test_guide_level_two_only_reads_preferences(self):
        self.retrieve.return_value = {
            "version": "v1",
            "items": [{"field": "preferences", "text": "优先工程案例", "refs": ["a"]}],
        }
        requests = self.guide_requests(iter([GUIDE]))
        self.cli("10", "--level", "2", "--json")
        self.site.profiles.assert_not_called()
        self.retrieve.assert_called_once()
        self.assertEqual(self.retrieve.call_args.args[1].model_key, "preferences")
        self.assertEqual(requests[0][1]["profile"], {"preferences": "优先工程案例"})
        self.assertIn("禁止调用工具", requests[0][0])

    def test_local_override(self):
        with (
            patch("example.cli.configure", side_effect=RuntimeError("local setup")),
            self.assertRaisesRegex(RuntimeError, "local setup"),
        ):
            from example.cli import Diagnostics, main

            with patch.object(
                sys,
                "argv",
                [
                    "example",
                    "profile",
                    "--mcp-config",
                    str(self.config),
                    "--tool-mode",
                    "local",
                ],
            ):
                main(Diagnostics(()))
        self.assertEqual(self.requests, [])

    def test_explicit_mcp(self):
        self.config.write_text('tool_mode = "local"\n')
        self.cli("profile", "--tool-mode", "mcp")
        self.assertEqual(set(self.requests), {"/mcp"})

    def test_mcp_stats(self):
        self.cli(
            "memories",
            "--knowledge-level",
            "fact",
            "--stats-only",
            "--group-by",
            "day",
            "--start",
            "2026-01-01",
        )
        args = self.retrieve.call_args
        self.assertEqual(args.args[1].knowledge_level, "fact")
        self.assertEqual(args.kwargs["limit"], 0)
        self.assertEqual(str(args.kwargs["start"]), "2026-01-01")
        self.assertEqual(args.kwargs["group_by"], "day")

    def test_direct_search(self):
        self.cli("memories", "推理", "--tool-mode", "direct", "--top-k", "3")
        self.assertEqual(self.requests, ["/api/v1/tools/search_memories"])
        self.assertEqual(self.retrieve.call_args.kwargs["limit"], 3)
        self.assertEqual(self.retrieve.call_args.kwargs["query"], "推理")

    def test_agent(self):
        async def workflow(run, guide):
            return await run.call(
                "query_user_data", filters={"knowledge_level": "fact"}
            )

        with patch.object(Run, "workflow", workflow), patch("example.cli.configure"):
            self.assertEqual(self.cli("01", "--json")["version"], "v1")
        self.assertEqual(set(self.requests), {"/mcp"})

    def test_remote_workflow(self):
        from tests.evaluation.test_context import model

        self.retrieve.return_value = {
            "version": "v1",
            "count": 1,
            "articles": 1,
            "items": [
                {
                    "kind": "fact",
                    "field": "浏览内容",
                    "text": "浏览文章",
                    "refs": ["event:1"],
                }
            ],
        }
        with (
            patch("example.agent.runtime.model", return_value=model(["text"])),
            patch("example.cli.configure"),
            patch.object(Run, "stream", return_value="已浏览文章"),
        ):
            result = self.cli(
                "ask", "昨天看了什么？", "--json", "--tool-mode", "direct"
            )
        self.assertEqual(result["evidence_refs"], ["event:1"])
        self.assertEqual(result["answer"], "已浏览文章")
        self.assertEqual(result["call_stats"]["context_model_calls"], 1)
        self.assertEqual(result["call_stats"]["retrieval_rounds"], 1)
        self.assertEqual(result["call_stats"]["tool_calls"], 1)
        self.assertEqual(len(result["timing_ms"]["planning_rounds"]), 1)
        self.assertEqual(len(result["timing_ms"]["retrieval_rounds"]), 1)
        self.assertTrue(
            {"total", "retrieval", "generation"} <= result["timing_ms"].keys()
        )
        self.assertIn("/api/v1/tools/query_user_data", self.requests)

    def test_reject_changed_version(self):
        self.retrieve.return_value = {"version": "v2", "items": []}

        async def workflow(run, guide):
            return await run.call("query_user_data", filters={})

        with (
            patch.object(Run, "workflow", workflow),
            patch("example.cli.configure"),
            self.assertRaises(SystemExit),
            patch("sys.stderr", new_callable=StringIO) as err,
        ):
            self.cli("01", "--json")
        self.assertIn("版本变化", err.getvalue())

    def test_mismatch(self):
        with (
            self.assertRaises(SystemExit),
            patch("sys.stderr", new_callable=StringIO) as err,
        ):
            self.cli("profile", "--user", "yi")
        self.assertIn("不匹配", err.getvalue())

    def test_uid_without_token(self):
        with patch.dict(
            os.environ,
            PERSONA_TOKEN="",
            MCP_UID_ENABLED="1",
        ):
            self.app = FastAPI()
            install(self.app)
            self.cli("profile", "--uid", "810026943")
            registry.Site.assert_called_with("810026943", "extended")

    def test_missing_uid_does_not_use_token(self):
        self.config.write_text('tool_mode = "mcp"\nrequire_uid = true\n')
        with (
            self.assertRaises(SystemExit),
            patch("sys.stderr", new_callable=StringIO) as err,
        ):
            self.cli("profile")
        self.assertIn("--uid", err.getvalue())
        self.assertEqual(self.requests, [])

    def test_remote_uid_http_write(self):
        from fastapi.testclient import TestClient

        self.assertFalse(registry.MCP_TOOLS - registry.READ)
        headers = {"X-Persona-UID": "100001"}
        with patch.dict(os.environ, MCP_UID_ENABLED="1"):
            app = FastAPI()
            install(app)
            with TestClient(
                app, base_url="http://persona.internal", client=("192.0.2.1", 1234)
            ) as c:
                url = "/api/v1/tools/add_memory"
                message = {
                    "session_id": "s1",
                    "message_id": "m1",
                    "occurred_at": "2026-01-01T00:00:00Z",
                    "content": "测试",
                    "consent": True,
                }
                with patch(
                    "personainsight.tools.memory._change", return_value={"version": 1}
                ) as change:
                    self.assertEqual(
                        c.post(
                            url, headers=headers, json={"message": message}
                        ).status_code,
                        200,
                    )
                    registry.Site.assert_called_with("100001", "extended")
                    self.assertEqual(
                        c.post(
                            url,
                            headers=headers,
                            json={"message": dict(message, consent=False)},
                        ).status_code,
                        422,
                    )
                    change.assert_called_once()
                self.assertEqual(
                    c.post("/mcp", headers={"X-Persona-UID": "bad"}).status_code, 400
                )
                self.assertEqual(
                    c.post(
                        "/mcp", headers={**headers, "Authorization": "Bearer x"}
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    c.post(
                        "/mcp", headers={**headers, "Origin": "http://localhost"}
                    ).status_code,
                    403,
                )
                self.assertEqual(c.post(url, json={}).status_code, 401)

    def test_uid_disabled(self):
        from fastapi.testclient import TestClient

        with patch.dict(os.environ, MCP_UID_ENABLED="0"):
            app = FastAPI()
            install(app)
            with TestClient(app) as c:
                for path in ("/mcp", "/api/v1/tools/add_memory"):
                    self.assertEqual(
                        c.post(path, headers={"X-Persona-UID": "100001"}).status_code,
                        403,
                    )

    def test_uid_remote_mcp(self):
        with patch.dict(
            os.environ,
            MCP_UID_ENABLED="1",
            PERSONA_URL="http://persona.internal:28888",
            MCP_ALLOWED_HOSTS="persona.internal:28888",
            PERSONA_TOKEN="",
        ):
            self.app = FastAPI()
            install(self.app)
            self.cli("profile", "--uid", "810026943")
            registry.Site.assert_called_with("810026943", "extended")

    def test_uid_remote_direct(self):
        with patch.dict(
            os.environ,
            MCP_UID_ENABLED="1",
            PERSONA_URL="http://persona.internal:28888",
            PERSONA_TOKEN="",
        ):
            self.app = FastAPI()
            install(self.app)
            self.cli("memories", "--tool-mode", "direct", "--uid", "815741061")
            registry.Site.assert_called_with("815741061", "extended")
            self.assertEqual(self.requests, ["/api/v1/tools/query_user_data"])

    def test_exact_memory_id(self):
        self.cli("memories", "--memory-id", "m1")
        filters = self.retrieve.call_args.args[1]
        self.assertEqual(filters.memory_id, "m1")
        self.assertIsNone(filters.status)

    def test_agent_hides_subject_but_preserves_evidence(self):
        from example.remote import agent_evidence

        row = {
            "text": "研究组（工号 815741061）",
            "refs": ["chat:815741061:1"],
            "sources": {"doc": {"content": "815741061"}},
            "quotes": {"doc": "815741061"},
        }
        masked = agent_evidence({"items": [row]}, "815741061")["items"][0]
        self.assertNotIn("815741061", masked["text"])
        self.assertNotIn("815741061", masked["sources"]["doc"]["content"])
        self.assertNotIn("815741061", masked["quotes"]["doc"])
        self.assertEqual(masked["refs"], row["refs"])
        self.assertIn("815741061", row["text"])

    def test_missing_user_is_not_reported_as_invalid_tool_arguments(self):
        from personainsight.repositories.local import UserNotOnboarded

        for mode in ("mcp", "direct"):
            with self.subTest(mode=mode), patch.dict(os.environ, MCP_UID_ENABLED="1"):
                self.app = FastAPI()
                install(self.app)
                registry.Site.side_effect = UserNotOnboarded("81002694")
                with (
                    self.assertRaises(SystemExit),
                    patch("sys.stderr", new_callable=StringIO) as err,
                ):
                    self.cli("profile", "--tool-mode", mode, "--uid", "81002694")
                self.assertIn("未找到工号 81002694", err.getvalue())
                self.assertIn("同步", err.getvalue())
                self.assertNotIn("工具参数错误", err.getvalue())

    def test_remote_output_arrives_before_workflow_returns(self):
        for mode in ("mcp", "direct"):
            output = StringIO()

            async def workflow(run, guide, output=output):
                run.write.event("执行", "查询中")
                self.assertIn("查询中", output.getvalue())
                run.write("回答第一段")
                self.assertTrue(output.getvalue().endswith("回答第一段"))
                run.write("第二段")
                return {"answer": "回答第一段第二段"}

            with (
                self.subTest(mode=mode),
                patch.object(
                    sys,
                    "argv",
                    [
                        "example",
                        "01",
                        "--tool-mode",
                        mode,
                        "--mcp-config",
                        str(self.config),
                    ],
                ),
                patch("sys.stdout", output),
                patch("example.cli.configure"),
                patch.object(Run, "workflow", workflow),
                patch("example.cli.connect_tools", return_value=self.fake_connection()),
            ):
                run()
                self.assertTrue(
                    output.getvalue().startswith("【执行】查询中\n回答第一段第二段")
                )
                self.assertIn("【耗时】总耗时", output.getvalue())

    @staticmethod
    def fake_connection():
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def connect():
            async def state(name, args):
                return {
                    "uid": "100001",
                    "dataset": "extended",
                    "now": datetime.now(UTC).isoformat(),
                    "version": "v1",
                    "personalization": True,
                }

            yield state

        return connect()
