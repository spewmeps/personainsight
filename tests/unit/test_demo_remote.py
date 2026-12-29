"""Offline protocol tests using the real MCP and HTTP ASGI routes."""

import asyncio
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

GUIDE = """1|读完《重新审视 vLLM 推理性能》，我们该怎样衡量回答是否流畅？|对比连续批处理的实验结果，可以判断生成间隔和延迟之间的取舍。|为什么模型更快开始回答，用户反而觉得生成过程更卡？
2|《动态推测解码》能给智能体的推理加速带来哪些新思路？|文章比较动态方案的加速比，可以判断置信度变化带来的计算开销。|在哪些场景下让小模型提前猜答案反而会拖慢推理？
4|《昇腾 ACL 图优化》揭示了哪些容易被忽视的性能瓶颈？|文章分析了资源消耗和捕获尺寸之间的关系，便于评估部署成本。|同一台设备上执行方式不同，为什么会影响模型的运行效率？
2,3|如何在算力不变时服务更多智能体？|对比动态推测解码与多副本推理服务的请求路由，可以判断各自的优化空间。|推测解码和请求调度分别适合解决哪些推理瓶颈？
1,3,5|智能体响应慢，真的是模型的问题吗？|结合分块预填充、负载均衡与链路追踪，对比各阶段耗时。|怎样区分智能体响应慢是因为模型计算、请求分配还是排队？"""


def discovery_card(topic):
    return {
        "type": "profile_discovery",
        "article_ids": [],
        "recommendation": f"根据你对推理的关注，想了解{topic}的新进展吗？",
        "reason": f"通过近期实践了解{topic}的适用范围。",
        "question": f"帮我查找本周发布的{topic}相关文章，精选三篇并附原文链接。",
    }


class RemoteDemoTests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"QUESTION_INCLUDE_REASON": "0"}))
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

    def test_standalone_recommend_agent(self):
        from example.question_recommend_agent import run_question_recommend_agent

        self.site.profiles.return_value = {"interests": {"text": "100001 关注推理"}}
        inputs = []

        def respond(request):
            data = json.loads(request.content)
            self.assertEqual(data["model"], "guide-test")
            self.assertEqual(
                str(request.url), "https://model.invalid/v1/chat/completions"
            )
            self.assertEqual(request.headers["Authorization"], "Bearer test-key")
            payload = json.loads(data["messages"][1]["content"])
            inputs.append(payload)
            self.assertNotIn("100001", str(payload))
            self.assertNotIn("https://", str(payload))
            self.assertNotIn("articles", payload)
            self.assertNotIn("question", payload)
            if payload["content"]:
                self.assertEqual(
                    payload["content"][0],
                    {
                        "id": 1,
                        "title": "A",
                        "summary": "摘要 A",
                        "author": "作者 A",
                        "department": "推理团队",
                        "technical_elements": ["推理", "调度"],
                    },
                )
            prompt = data["messages"][0]["content"]
            self.assertIn("禁止调用工具", prompt)
            self.assertIn("能否兑现 recommend 的承诺", prompt)
            self.assertIn("不要写成文章摘要", prompt)
            self.assertIn("沿用 recommend 的核心问句", prompt)
            self.assertIn("点击后才解答", prompt)
            self.assertEqual(
                "重新选题" in prompt,
                bool(payload["profile"]) and payload["scene_type"] == "home",
            )
            self.assertEqual("最近关注" in prompt, bool(payload["profile"]))
            self.assertEqual("[标题](URL)" in prompt, bool(payload["content"]))
            if not payload["content"]:
                self.assertIn("仅画像探索 100%", prompt)
                self.assertIn("不能只列技术名词", prompt)
                self.assertIn("建议25～50字", prompt)
                self.assertNotIn("[1]", prompt)
                self.assertNotIn("混排", prompt)
            elif payload["scene_type"] == "home":
                self.assertIn("具体问句引导点击", prompt)
                self.assertIn("文章结合画像 80%（约4条）", prompt)
                self.assertIn("仅画像探索 20%（约1条）", prompt)
                self.assertIn("在 recommend 里直接点出读者的具体任务或兴趣", prompt)
                self.assertNotIn("首字延迟", prompt)
            elif payload["scene_type"] == "column":
                self.assertIn("文章结合画像 60%（约3条）", prompt)
                self.assertIn("部门 20%（约1条）", prompt)
                self.assertIn("栏目主题", prompt)
            else:
                self.assertIn("严格按上述详情任务顺序执行", prompt)
                self.assertIn("文章本身 40%（约2条）", prompt)
                self.assertIn("作者、部门、技术要素 60%（约3条）", prompt)
                self.assertNotIn("仅画像探索", prompt)
                for intent in ("总结", "精读", "作者追踪", "相似阅读", "技术追踪"):
                    self.assertIn(intent, prompt)
                self.assertNotIn("反而更卡", prompt)
            text = (
                "联读[1]与[2]，怎样加速推理？" if payload["content"] else "探索推理技术"
            )
            content = {
                "column_pick": {"id": 2, "topic": "调度"},
                "recommendations": [
                    {
                        "recommend": text,
                        "question": "哪些方法能加速推理？",
                        "reason": "比较不同方案。",
                    }
                ],
            }
            return httpx.Response(
                200, json={"choices": [{"message": {"content": json.dumps(content)}}]}
            )

        def client(**kwargs):
            if "headers" in kwargs:
                return self.client(
                    transport=httpx.ASGITransport(app=self.app), **kwargs
                )
            return self.client(transport=httpx.MockTransport(respond), **kwargs)

        async def exercise():
            async with self.app.router.lifespan_context(self.app):
                for enabled, supplied, scene in [
                    (True, True, "home"),
                    (True, True, "column"),
                    (True, False, "column"),
                    (True, True, "detail"),
                    (False, True, "detail"),
                ]:
                    rows = [
                        {
                            "title": name,
                            "url": f"https://example.org/{name}",
                            "summary": f"摘要 {name}",
                            "author": f"作者 {name}",
                            "department": "推理团队",
                            "technical_elements": ["推理", "调度"],
                        }
                        for name in ("A", "B")
                    ]
                    emitted = []
                    result = await run_question_recommend_agent(
                        "100001",
                        content=rows if supplied else [],
                        scene_type=scene,
                        column_name="推理引擎" if scene == "column" else "",
                        count=5,
                        use_profile=enabled,
                        emit=lambda number, card, output=emitted: output.append(card),
                    )
                    self.assertEqual(result, emitted)
                    if scene == "column" and supplied:
                        weekly = emitted.pop(0)
                        self.assertIn("推理引擎栏目本周", weekly["recommend"])
                        self.assertIn("调度", weekly["question"])
                        self.assertIn("[B](https://example.org/B)", weekly["question"])
                    self.assertEqual(len(emitted), 1)
                    self.assertEqual(inputs[-1]["scene_type"], scene)
                    self.assertEqual(bool(inputs[-1]["profile"]), enabled)
                    self.assertEqual(set(emitted[0]), {"recommend", "question"})
                    for key in ("question", "recommend"):
                        self.assertEqual(
                            emitted[0][key].count("https://"), 2 if supplied else 0
                        )

        with (
            patch.dict(
                os.environ,
                QUESTION_MODEL="guide-test",
                MCP_UID_ENABLED="1",
                QUESTION_API_KEY="",
                LLM_API_KEY="test-key",
                QUESTION_BASE_URL="https://model.invalid/v1",
                QUESTION_INCLUDE_REASON="1",
            ),
            patch("httpx.AsyncClient", side_effect=client),
        ):
            self.app = FastAPI()
            install(self.app)
            asyncio.run(exercise())
        self.assertEqual(len(inputs), 5)
        self.assertEqual(self.site.profiles.call_count, 4)

    def test_personalized_recommendation_keeps_author_title_and_link_together(self):
        from example.question_recommend_agent import run_question_recommend_agent

        def respond(request):
            data = json.loads(json.loads(request.content)["messages"][1]["content"])
            self.assertEqual(data["followed_authors"], {"1": ["陈老师"]})
            self.assertNotIn("李老师", str(data["profile"]))
            self.assertEqual(data["content"][0]["title"], "多轮问答缓存实测")
            rows = [
                {"recommend": "你关注的陈老师分享了[1]。", "question": "请总结[1]。"},
                {
                    "recommend": "你的问答助手如何减少重复计算？",
                    "question": "请结合[1]分析缓存复用。",
                },
            ]
            return httpx.Response(
                200, json={"choices": [{"message": {"content": json.dumps(rows)}}]}
            )

        with (
            patch.dict(
                os.environ,
                QUESTION_MODEL="test",
                QUESTION_BASE_URL="https://example.org",
                QUESTION_API_KEY="test",
            ),
            patch(
                "httpx.AsyncClient",
                side_effect=lambda **kw: self.client(
                    transport=httpx.MockTransport(respond), **kw
                ),
            ),
        ):
            cards = asyncio.run(
                run_question_recommend_agent(
                    None,
                    [
                        {
                            "title": "其他文章",
                            "summary": "其他内容",
                            "url": "https://example.org/a",
                        },
                        {
                            "title": "多轮问答缓存实测",
                            "summary": "缓存复用",
                            "author": "陈老师、周老师",
                            "url": "https://example.org/b",
                        },
                    ],
                    count=2,
                    sample_profile={
                        "interests": "关注专家：陈老师、李老师。",
                        "current_focus": "优化多轮问答",
                    },
                )
            )
        self.assertEqual(len(cards), 2)
        for card in cards:
            self.assertIn(
                "《**[多轮问答缓存实测](https://example.org/b)**》", card["recommend"]
            )
            self.assertEqual(card["question"].count("https://example.org/b"), 1)

    def test_standalone_detail_links_preserve_long_recommendations(self):
        from example.question_recommend_agent import run_question_recommend_agent

        title = "多副本部署场景下的推理路由和负载均衡实践"
        rows = [
            {
                "title": title,
                "summary": "缓存与路由",
                "url": "https://example.org/1",
                "technical_elements": ["路由"],
            },
            {
                "title": "调度策略",
                "summary": "任务调度",
                "url": "https://example.org/2",
            },
        ]
        response = [
            {"recommend": "[2]如何分配任务？", "question": "如何分配任务？"},
            {"recommend": "[1]如何选择路由？", "question": "请阅读[2]，如何选择路由？"},
            {"recommend": "[1]" + "长" * 60, "question": "长" * 60 + "？"},
            {"recommend": "[1|路由评测]" + "长" * 60, "question": "怎样评估路由？"},
            {
                "recommend": "[1|推理路由]如何兼顾缓存与负载？",
                "question": f"阅读{title}，如何兼顾缓存与负载？",
            },
            {"recommend": "[1]如何避免热点？", "question": "如何避免热点？"},
            {
                "recommend": "[1|缓存复用]如何计算命中率？",
                "question": "请结合[1]分析缓存复用率。",
            },
            {"recommend": "[1]" + "vLLM、SGLang 和 GPUWorks " * 10 + "如何选型？", "question": "如何验证英文标题？"},
        ]

        def respond(request):
            prompt = json.loads(request.content)["messages"][0]["content"]
            self.assertIn("文章本身 40%（约3条）", prompt)
            self.assertIn("作者、部门、技术要素 60%（约4条）", prompt)
            return httpx.Response(
                200, json={"choices": [{"message": {"content": json.dumps(response)}}]}
            )

        with (
            patch.dict(
                os.environ,
                QUESTION_MODEL="test",
                QUESTION_BASE_URL="https://example.org",
                QUESTION_API_KEY="test",
            ),
            patch(
                "httpx.AsyncClient",
                side_effect=lambda **kwargs: self.client(
                    transport=httpx.MockTransport(respond), **kwargs
                ),
            ),
        ):
            cards = asyncio.run(
                run_question_recommend_agent(
                    None, rows, "detail", count=7, use_profile=False
                )
            )
        self.assertEqual(len(cards), 6)
        link = f"[{title}](https://example.org/1)"
        self.assertEqual(cards[0]["recommend"], link + "长" * 60)
        self.assertTrue(cards[0]["question"].endswith("长" * 60 + "？"))
        self.assertEqual(cards[1]["recommend"], "[路由评测](https://example.org/1)" + "长" * 60)
        self.assertIn("[推理路由](https://example.org/1)", cards[2]["recommend"])
        self.assertIn(link, cards[3]["recommend"])
        self.assertEqual(cards[4]["question"], f"请结合{link}分析缓存复用率。")
        self.assertEqual(cards[5]["recommend"], response[-1]["recommend"].replace("[1]", link))
        for card in cards:
            self.assertIn(f"[{title}](https://example.org/1)", card["question"])
            self.assertNotIn("…", card["question"])

    def test_standalone_content_validation(self):
        from example.question_recommend_agent import run_question_recommend_agent

        with self.assertRaisesRegex(ValueError, "首页每次最多"):
            asyncio.run(run_question_recommend_agent(None, [], count=11, use_profile=False))
        for content, error in [
            ("旧版文本", TypeError),
            ([], ValueError),
            (
                [{"title": "标题", "summary": "摘要", "technical_elements": 123}],
                TypeError,
            ),
        ]:
            with self.subTest(content=content), self.assertRaises(error):
                asyncio.run(
                    run_question_recommend_agent(None, content, use_profile=False)
                )

    def test_standalone_recommend_runner(self):
        from example.run_question_recommend import main

        def respond(request):
            data = json.loads(request.content)
            self.assertEqual(data["model"], "fallback")
            self.assertEqual(
                len(json.loads(data["messages"][1]["content"])["content"]), 5
            )
            content = {
                "recommendations": [
                    {
                        "recommend": "[2]怎样提高推理效率？",
                        "question": "怎样提高推理效率？",
                    }
                ]
            }
            return httpx.Response(
                200, json={"choices": [{"message": {"content": json.dumps(content)}}]}
            )

        with (
            patch.object(sys, "argv", ["run_question_recommend.py", "--count", "1"]),
            patch.dict(
                os.environ,
                QUESTION_MODEL="",
                LLM_MODEL="fallback",
                QUESTION_BASE_URL="",
                LLM_BASE_URL="https://model.invalid",
                LLM_API_KEY="test-key",
            ),
            patch(
                "httpx.AsyncClient",
                side_effect=lambda **kwargs: self.client(
                    transport=httpx.MockTransport(respond), **kwargs
                ),
            ),
            patch("sys.stdout", new_callable=StringIO) as output,
        ):
            self.assertEqual(main(), 0)
        card = json.loads(output.getvalue())[0]
        self.assertEqual(set(card), {"recommend", "question"})
        self.assertIn("[动态推测解码](", card["question"])
        self.site.profiles.assert_not_called()

    def guide_requests(self, replies):
        requests = []

        def respond(request):
            payload = json.loads(request.content)
            self.assertEqual(payload["response_format"], {"type": "json_object"})
            messages = payload["messages"]
            requests.append(
                (messages[0]["content"], json.loads(messages[1]["content"]))
            )
            chunks = next(replies)
            if isinstance(chunks, str):
                chunks = [chunks]
            events = [
                json.dumps({"choices": [{"delta": {"content": chunk}}]})
                for chunk in chunks
            ]
            return httpx.Response(
                200, text="".join(f"data: {event}\n\n" for event in [*events, "[DONE]"])
            )

        endpoint = self.enterContext(
            patch("example.question_agent.agent.endpoint")
        ).return_value
        endpoint.model = "test"
        endpoint.headers = {}
        endpoint.chat_url = "https://test.invalid/chat/completions"
        transport = self.enterContext(patch("example.question_agent.agent.httpx"))
        transport.HTTPError = httpx.HTTPError
        transport.HTTPStatusError = httpx.HTTPStatusError
        transport.AsyncClient.side_effect = lambda **kwargs: self.client(
            transport=httpx.MockTransport(respond)
        )
        self.enterContext(patch("example.cli.configure"))
        self.enterContext(
            patch("example.agent.runtime.model", side_effect=AssertionError("planner"))
        )
        return requests

    def test_guide_compact_batch(self):
        rows = [
            {"recommendation": f"推荐你阅读[{refs}]。", "question": question}
            for refs, question in [
                ("2", "动态推测解码能否有效提升智能体的响应速度？"),
                ("1]和[3", "如何优化首字延迟？"),
                ("4", "怎样降低静态图开销？"),
                ("5", "如何定位请求瓶颈？"),
            ]
        ]
        rows.append(
            {"recommendation": "看看推理新进展", "question": "帮我找本周的推理文章。"}
        )
        invalid = [
            {**rows[0], "recommendation": value}
            for value in (
                "[0]",
                "[99]",
                "[1]和[1]",
                "[1][2][3][4]",
                "[2](https://fake.invalid)",
                "[x]",
            )
        ]
        requests = self.guide_requests(
            iter([json.dumps({"recommendations": invalid + rows}, ensure_ascii=False)])
        )
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        prompt, data = requests[0]
        self.assertIn("[文章名称](链接地址)", prompt)
        for field in ("type", "article_ids", "dispatch_prompt", "reason", "推荐理由"):
            self.assertNotIn(field, prompt + data["question"])
        self.assertEqual(set(result), {"recommendations"})
        cards = result["recommendations"]
        self.assertEqual(len(cards), 5)
        link = (
            "[动态推测解码](https://huggingface.co/blog/dynamic_speculation_lookahead)"
        )
        self.assertEqual(
            cards[0],
            {
                "recommendation": f"推荐你阅读{link}。",
                "question": f"请阅读{link}，{rows[0]['question']}",
            },
        )
        self.assertEqual(cards[-1], rows[-1])
        for field in ("question", "recommendation"):
            self.assertEqual(cards[1][field].count("https://"), 2)
            self.assertIn("[重新审视 vLLM 推理性能](", cards[1][field])
            self.assertIn("[更聪明的推理请求路由](", cards[1][field])

    def check_guide_reason(self, enabled):
        row = {
            "recommendation": "推荐[2]。",
            "question": "怎样提高推理速度？",
            "reason": "对比两种方案。",
        }
        payload = json.dumps({"recommendations": [row]}, ensure_ascii=False)
        requests = self.guide_requests(iter([payload]))
        result = self.cli("10", "--json")
        self.assertEqual("reason" in requests[0][0], enabled)
        card = result["recommendations"][0]
        self.assertEqual(card.get("reason"), row["reason"] if enabled else None)
        self.assertIn("stop_reason", result)

    @patch.dict(os.environ, QUESTION_INCLUDE_REASON="1")
    def test_guide_reason_enabled(self):
        self.check_guide_reason(True)

    def test_guide_reason_unset(self):
        os.environ.pop("QUESTION_INCLUDE_REASON", None)
        self.check_guide_reason(False)

    def test_guide_passes_whole_profile_without_planning(self):
        from example.cli import MENU

        self.site.profiles.return_value = {
            "interests": {"text": "基础模型评测、智能体系统", "refs": ["a"]},
            "identity_expertise": {"text": "研究组（工号 100001）", "refs": ["b"]},
        }
        requests = self.guide_requests(iter([GUIDE]))
        result = self.cli("10", "--json", "--details")
        self.site.profiles.assert_called_once()
        self.retrieve.assert_not_called()
        prompt, data = requests[0]
        self.assertIn("每条推荐都先从画像出发", prompt)
        self.assertIn("不限定个性化条数", prompt)
        self.assertIn("推荐你阅读", prompt)
        self.assertEqual(result["call_stats"]["guide_model_calls"], 1)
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
        self.assertEqual(len(result["recommendations"]), 5)

    def test_guide_discovery_only(self):
        rows = [
            discovery_card(topic)
            for topic in ("推理成本", "推理框架", "模型量化", "端侧部署", "推理评测")
        ]
        requests = self.guide_requests(
            iter([json.dumps({"recommendations": rows}, ensure_ascii=False)])
        )
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        self.assertIn("探索方向", requests[0][0])
        self.retrieve.assert_not_called()
        self.assertEqual(len(result["recommendations"]), 5)
        for card, row in zip(result["recommendations"], rows, strict=True):
            self.assertEqual(
                card, {key: row[key] for key in ("recommendation", "question")}
            )

    @patch.dict(os.environ, QUESTION_INCLUDE_REASON="1")
    def test_guide_mixed_batch_validates_bindings(self):
        discovery = discovery_card("推理成本")
        rows = [
            {**discovery, "article_ids": [1]},
            {**discovery, "type": "single_article"},
            {**discovery, "reason": "https://example.com"},
            {**discovery, "recommendation": "请阅读《未提供的文章》"},
            discovery,
        ]
        for line in GUIDE.splitlines()[1:]:
            ids, recommendation, reason, question = line.split("|")
            rows.append(
                {
                    "type": "multi_article" if "," in ids else "single_article",
                    "article_ids": list(map(int, ids.split(","))),
                    "recommendation": recommendation,
                    "reason": reason,
                    "question": question,
                }
            )
        requests = self.guide_requests(
            iter([json.dumps({"recommendations": rows}, ensure_ascii=False)])
        )
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        self.assertEqual(len(result["recommendations"]), 5)
        for card, row in zip(result["recommendations"], rows[4:], strict=True):
            self.assertEqual(set(card), {"recommendation", "reason", "question"})
            self.assertEqual(card["reason"], row["reason"])
            for key in ("recommendation", "question"):
                self.assertEqual(card[key].count("https://"), len(row["article_ids"]))

    def test_guide_partial_batch_never_retries(self):
        lines = GUIDE.splitlines()
        requests = self.guide_requests(iter(["\n".join(lines[:3])]))
        result = self.cli("questions", "--json", "--tool-mode", "direct", "--details")
        self.assertEqual(len(requests), 1)
        self.retrieve.assert_not_called()
        self.assertEqual(result["call_stats"]["guide_model_calls"], 1)
        self.assertEqual(result["call_stats"]["supplement_calls"], 0)
        self.assertEqual(result["model_count"], 3)
        self.assertTrue(result["stop_reason"])

    @patch.dict(os.environ, QUESTION_INCLUDE_REASON="true")
    def test_guide_json_across_chunks_skips_only_invalid_items(self):
        rows = []
        for line in GUIDE.splitlines():
            ids, recommendation, reason, question = line.split("|")
            rows.append(
                {
                    "article_ids": [int(value) for value in ids.split(",")],
                    "recommendation": recommendation,
                    "reason": reason,
                    "question": question,
                }
            )
        rows[0]["reason"] += "对比 A | B。"
        payload = json.dumps(
            {
                "recommendations": [
                    {"article_ids": [1]},
                    {**rows[0], "article_ids": [0]},
                    *rows,
                ]
            },
            ensure_ascii=False,
            indent=2,
        )
        chunks = [payload[offset : offset + 7] for offset in range(0, len(payload), 7)]
        requests = self.guide_requests(iter([chunks]))
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        self.assertEqual(len(result["recommendations"]), 5)
        self.assertEqual(result["recommendations"][0]["reason"], rows[0]["reason"])
        self.assertEqual(result["recommendations"][-1]["question"].count("https://"), 3)

    def test_guide_truncated_json_keeps_complete_cards(self):
        ids, text, reason, question = GUIDE.splitlines()[0].split("|")
        card = {
            "article_ids": [int(ids)],
            "recommendation": text,
            "reason": reason,
            "question": question,
        }
        response = '{"recommendations":[' + json.dumps(card) + ',{"article_ids":'
        requests = self.guide_requests(iter([response]))
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        self.assertTrue(result["recommendations"][0]["question"].endswith(question))
        self.assertIn("不完整", result["stop_reason"])

    def test_guide_legacy_markdown_table(self):
        table = "\n".join(f"| {line} |" for line in GUIDE.splitlines())
        requests = self.guide_requests(iter([table]))
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        self.assertEqual(len(result["recommendations"]), 5)

    def test_guide_streams_one_batch_and_rejects_duplicates(self):
        lines = GUIDE.splitlines()
        wrong_title = lines[1].replace("动态推测解码", "更聪明的推理请求路由")
        duplicate = "|".join([*lines[1].split("|")[:3], lines[0].split("|")[3]])
        repeated_article = lines[0].replace("读完", "看过").replace("为什么", "为何")
        chunks = [
            lines[0][:9],
            lines[0][9:] + "\n",
            f"{wrong_title}\n{duplicate}\n{repeated_article}\n",
            "\n".join(lines[1:]),
        ]
        requests = self.guide_requests(iter([chunks]))
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        for card, line in zip(result["recommendations"], lines, strict=True):
            self.assertTrue(card["question"].endswith(line.split("|")[3]))
        self.assertIn("dynamic_speculation", result["recommendations"][1]["question"])

    @patch.dict(os.environ, QUESTION_INCLUDE_REASON="yes")
    def test_guide_preserves_model_paraphrase(self):
        lines = GUIDE.splitlines()
        reason = "摘要提到的取舍，能帮你判断让助手提前猜答案究竟值不值得。"
        lines[1] = lines[1].replace(lines[1].split("|")[2], reason)
        requests = self.guide_requests(iter(["\n".join(lines)]))
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        self.assertEqual(result["recommendations"][1]["reason"], reason)

    def test_guide_rejects_missing_title(self):
        lines = GUIDE.splitlines()
        missing_title = lines[1].replace("《动态推测解码》", "动态推测解码")
        requests = self.guide_requests(
            iter(["\n".join([missing_title, lines[0], *lines[2:]])])
        )
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        self.assertEqual(len(result["recommendations"]), 4)

    def test_guide_joint_titles_and_dispatch(self):
        requests = self.guide_requests(iter([GUIDE]))
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        self.assertNotIn("url", requests[0][1]["articles"][0])
        articles = json.loads(
            (
                Path(__file__).parents[2]
                / "example/datasets/fixtures/question_articles.json"
            ).read_text()
        )
        for card, line in zip(
            result["recommendations"], GUIDE.splitlines(), strict=True
        ):
            ids, _, _, question = line.split("|")
            self.assertEqual(set(card), {"recommendation", "question"})
            self.assertTrue(card["question"].startswith("请阅读"))
            self.assertTrue(card["question"].endswith(question))
            for index in ids.split(","):
                article = articles[int(index) - 1]
                link = f"[{article['short_title']}]({article['url']})"
                for value in card.values():
                    self.assertEqual(value.count(link), 1)

    def test_guide_rejects_invalid_dispatch(self):
        lines = GUIDE.splitlines()
        joint = lines[-1]
        invalid = [
            joint.replace("1,3,5", ids) for ids in ("1,1,5", "1,3,9", "1,2,3,5", "0,5")
        ]
        invalid.extend(
            [
                joint.replace("智能体响应慢", "《动态推测解码》中的智能体响应慢"),
                joint + " https://fake.invalid",
                joint.rsplit("|", 1)[0] + "|" + "长" * 50 + "？",
                joint.rsplit("|", 1)[0] + "|怎样判断响应慢的原因？又该优先做哪些优化？",
            ]
        )
        self.guide_requests(iter(["\n".join(invalid + lines)]))
        result = self.cli("10", "--json")
        for card, line in zip(result["recommendations"], lines, strict=True):
            self.assertTrue(card["question"].endswith(line.split("|")[3]))

    def test_guide_empty_profile_uses_article_only_prompt(self):
        self.site.profiles.return_value = {"interests": {"text": "  ", "refs": []}}
        rows = [discovery_card("推理成本"), *GUIDE.splitlines()]
        requests = self.guide_requests(
            iter([json.dumps({"recommendations": rows}, ensure_ascii=False)])
        )
        result = self.cli("10", "--json")
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0][1]["profile"], {})
        self.assertIn("直接围绕原始问题", requests[0][0])
        self.assertTrue(
            all("https://" in card["question"] for card in result["recommendations"])
        )
        self.assertNotIn("推荐你阅读", requests[0][0])
        self.assertEqual(len(result["recommendations"]), 5)

    def test_guide_disabled_no_personal_data(self):
        self.site.get.return_value = False
        requests = self.guide_requests(iter(["补查|current_focus\n" + GUIDE]))
        self.cli("10", "--json")
        self.site.profiles.assert_not_called()
        self.retrieve.assert_not_called()
        self.assertEqual(requests[0][1]["profile"], {})
        self.assertNotIn("推荐你阅读", requests[0][0])
        self.assertEqual(len(requests), 1)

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
