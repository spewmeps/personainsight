"""Exercise the Context Agent's real LangGraph middleware without network calls."""

import asyncio
import json
from datetime import datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from example.agent.context import ContextAgent, ToolInputError


class ScriptedModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def model(*fields):
    intent = {
        "task": "浏览历史",
        "needs_site_data": True,
        "explicit_personal_request": True,
        "needs_web": False,
        "data_needed": ["浏览记录"],
    }
    selection = {
        "task": "浏览历史",
        "selected": ["K1"],
        "web_terms": [],
        "complete": True,
        "missing": [],
    }
    calls = []
    for i, value in enumerate(fields):
        args = {
            "filters": {"knowledge_level": "fact", "source_type": "view"},
            "start": "2026-12-21",
            "end": "2026-12-22",
            "fields": value,
        }
        calls.append(
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "query_user_data", "args": args, "id": f"call_{i}"}
                ],
            )
        )
    return ScriptedModel(
        responses=[
            AIMessage(content=json.dumps(intent)),
            *calls,
            AIMessage(content=json.dumps(selection)),
        ]
    )


class ContextTest(IsolatedAsyncioTestCase):
    def setUp(self):
        now = datetime(2026, 12, 22)
        self.run_data = SimpleNamespace(
            q="我昨天浏览了什么？",
            level=3,
            scope="auto",
            site=SimpleNamespace(now=now, today=now.date()),
            check=Mock(),
            verify=AsyncMock(),
            remote=False,
            write=Mock(),
            call=AsyncMock(return_value={"items": []}),
        )
        self.agent = ContextAgent(self.run_data)

    async def test_profile_summary_uses_one_exact_query(self):
        keys = ["identity_expertise", "current_focus"]
        llm = model()
        intent = json.loads(llm.responses[0].content)
        intent.update(task="岗位和当前工作", profile_keys=keys)
        llm.responses = [AIMessage(content=json.dumps(intent))]
        self.run_data.call.return_value = {
            "items": [
                {"model_key": k, "field": k, "kind": "profile", "text": k, "refs": []}
                for k in reversed(keys)
            ]
        }
        chosen = await self.agent.select(llm, [])
        self.assertEqual(chosen.selected, ["K2", "K1"])
        self.run_data.call.assert_awaited_once()
        self.assertEqual(
            self.run_data.call.await_args.kwargs["filters"],
            {"knowledge_level": "profile", "IN": {"model_key": keys}},
        )
        self.assertEqual(self.agent.rounds, 0)

    async def test_missing_profile_falls_back_to_agent(self):
        llm = model(["text"])
        intent = json.loads(llm.responses[0].content)
        intent["profile_keys"] = ["current_focus"]
        llm.responses[0] = AIMessage(content=json.dumps(intent))
        chosen = await self.agent.select(llm, [])
        self.assertEqual(chosen.selected, ["K1"])
        self.assertEqual(self.agent.count, 5)
        self.assertEqual(
            [
                call.kwargs["filters"]["knowledge_level"]
                for call in self.run_data.call.await_args_list
            ],
            ["profile", "memory", "observation", "fact", "fact"],
        )

    async def test_independent_reads_overlap_in_one_round(self):
        llm = model(["text"], ["text"])
        first, second = llm.responses[1:3]
        second.tool_calls[0]["args"]["filters"]["source_type"] = "favorite"
        first.tool_calls.extend(second.tool_calls)
        del llm.responses[2]
        # Neither call may finish until both are in flight.
        barrier = asyncio.Barrier(2)

        async def read(name, **args):
            await asyncio.wait_for(barrier.wait(), timeout=2)
            return {"items": []}

        self.run_data.call.side_effect = read
        await self.agent.select(llm, [])
        self.assertEqual(self.agent.count, 2)
        self.assertEqual(self.agent.rounds, 2)

    async def test_invalid_profile_statistics_never_reach_mcp(self):
        self.agent.profile_only = self.agent.preference_only = False
        with self.assertRaisesRegex(ValueError, "仅用于 fact"):
            await self.agent.tools[1].ainvoke(
                {"filters": {"knowledge_level": "profile"}, "limit": 0}
            )
        self.run_data.call.assert_not_awaited()

    async def test_single_day_and_page_size(self):
        self.agent.profile_only = self.agent.preference_only = False
        query = self.agent.tools[1]
        args = {
            "filters": {"knowledge_level": "fact", "event_date": "2026-12-21"},
            "start": "2026-12-21",
            "end": "2026-12-22",
            "limit": 50,
        }
        await query.ainvoke(args)
        sent = self.run_data.call.await_args.kwargs
        self.assertEqual(sent["limit"], 20)
        self.assertEqual(sent["filters"]["event_date"], "2026-12-21")
        self.assertIsNone(sent["start"])
        self.assertIsNone(sent["end"])
        with self.assertRaisesRegex(ValueError, "冲突"):
            await query.ainvoke({**args, "end": "2026-12-24"})
        self.run_data.call.assert_awaited_once()

    async def test_encoded_fields_and_duplicate(self):
        selection = await self.agent.select(model('["text"]', ["text"]), [])
        self.assertEqual(selection.selected, ["K1"])
        self.run_data.call.assert_awaited_once()
        self.assertIn("text", self.run_data.call.await_args.kwargs["fields"])

    async def test_failed_request_can_retry(self):
        self.run_data.call.side_effect = [ToolInputError("参数错误"), {"items": []}]
        selection = await self.agent.select(model(["text"], ["text"]), [])
        self.assertEqual(selection.selected, ["K1"])
        self.assertEqual(self.run_data.call.await_count, 2)

    async def test_invalid_fields_keep_validation_error(self):
        with self.assertRaisesRegex(RuntimeError, "query_user_data.*fields"):
            await self.agent.select(model(*(['["invalid"]'] * 5)), [])
        self.run_data.call.assert_not_awaited()
        self.assertEqual(self.agent.rounds, 6)

    async def test_recent_interest_requires_dated_facts_even_with_profile(self):
        self.run_data.q = "我最近关注什么？"
        llm = model()
        intent = json.loads(llm.responses[0].content)
        intent.update(task="近期关注", profile_keys=["interests"])
        llm.responses[0] = AIMessage(content=json.dumps(intent))
        self.run_data.call.return_value = {"items": [], "count": 0, "articles": 0}
        chosen = await self.agent.select(llm, [])
        args = self.run_data.call.await_args.kwargs
        self.assertEqual(args["filters"], {"knowledge_level": "fact"})
        self.assertEqual((args["start"], args["end"]), ("2026-12-16", "2026-12-23"))
        self.assertEqual(args["group_by"], "topic")
        self.assertFalse(chosen.complete)
        self.assertIn("K1", chosen.selected)

    async def test_profile_gap_keeps_hits_and_searches_other_levels(self):
        self.run_data.q = "我的岗位和当前工作是什么？"
        llm = model()
        intent = json.loads(llm.responses[0].content)
        intent.update(
            task="工作介绍", profile_keys=["identity_expertise", "current_focus"]
        )
        llm.responses[0] = AIMessage(content=json.dumps(intent))
        self.run_data.call.side_effect = [
            {
                "items": [
                    {
                        "field": "identity_expertise",
                        "model_key": "identity_expertise",
                        "text": "研究员",
                        "kind": "profile",
                        "refs": ["a"],
                    }
                ]
            },
            {"items": []},
            {"items": []},
            {"items": []},
        ]
        sel = await self.agent.select(llm, [])
        self.assertEqual(sel.selected, ["K1"])
        self.assertEqual(self.agent.ledger["K1"][1]["text"], "研究员")
        self.assertEqual(self.agent.count, 4)
        with self.assertRaisesRegex(ValueError, "所需画像已查询"):
            await self.agent.tools[0].ainvoke(
                {"query": "岗位", "filters": {"knowledge_level": "profile"}}
            )
        self.assertEqual(self.agent.count, 4)

    async def test_reuse_normalized_request(self):
        self.agent.preference_only = self.agent.profile_only = False
        tool = self.agent.tools[1]
        args = {
            "filters": {"knowledge_level": "fact"},
            "fields": ["text", "source_type"],
        }
        first = await tool.ainvoke(args)
        second = await tool.ainvoke(
            {**args, "fields": ["source_type", "text"], "limit": 10}
        )
        self.assertEqual(first, second)
        self.run_data.call.assert_awaited_once()
        self.assertEqual(len(self.agent.ledger), 1)
