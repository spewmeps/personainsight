"""Exercise the bounded retrieval planner and real tool validation offline."""

import asyncio
import json
from datetime import datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from example.agent.context import ContextAgent, ToolInputError
from example.agent.planning import RetrievalLimits


def query(fields, source="view"):
    return {
        "tool": "query_user_data",
        "filters": {"knowledge_level": "fact", "source_type": source},
        "start": "2026-12-21",
        "end": "2026-12-22",
        "fields": fields,
    }


def model(*fields, follow=None, **overrides):
    intent = {
        "task": "浏览历史",
        "needs_site_data": True,
        "explicit_personal_request": True,
        "needs_web": False,
        "data_needed": ["浏览记录"],
        "queries": [query(f) for f in fields],
        **overrides,
    }
    return FakeMessagesListChatModel(
        responses=[
            AIMessage(content=json.dumps(intent)),
            AIMessage(content=json.dumps(follow or {})),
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
        keys = ["identity_expertise"]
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
        self.assertEqual(chosen.selected, ["K1"])
        self.run_data.call.assert_awaited_once()
        self.assertEqual(
            self.run_data.call.await_args.kwargs["filters"],
            {"knowledge_level": "profile", "IN": {"model_key": keys}},
        )
        self.assertEqual(self.agent.rounds, 1)
        self.assertEqual(len(self.agent.plan_ms), 1)

    async def test_missing_profile_falls_back_to_agent(self):
        llm = model(
            profile_keys=["current_focus"], follow={"queries": [query(["text"])]}
        )
        chosen = await self.agent.select(llm, [])
        self.assertEqual(chosen.selected, ["K1"])
        self.assertEqual(self.agent.count, 2)
        self.assertEqual(self.agent.rounds, 2)
        self.assertEqual(
            [
                c.kwargs["filters"]["knowledge_level"]
                for c in self.run_data.call.await_args_list
            ],
            ["profile", "fact"],
        )

    async def test_independent_reads_overlap_in_one_round(self):
        llm = model(queries=[query(["text"]), query(["text"], "favorite")])
        # Neither call may finish until both are in flight.
        barrier = asyncio.Barrier(2)

        async def read(name, **args):
            await asyncio.wait_for(barrier.wait(), timeout=2)
            return {"items": []}

        self.run_data.call.side_effect = read
        await self.agent.select(llm, [])
        self.assertEqual(self.agent.count, 2)
        self.assertEqual(self.agent.rounds, 1)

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
        selection = await self.agent.select(
            model(["text"], follow={"queries": [query(["text"])]}), []
        )
        self.assertEqual(selection.selected, ["K1"])
        self.assertEqual(self.run_data.call.await_count, 2)

    async def test_invalid_fields_keep_validation_error(self):
        with self.assertRaisesRegex(RuntimeError, "query_user_data.*fields"):
            await self.agent.select(
                model('["invalid"]', follow={"queries": [query(["invalid"])]}), []
            )
        self.run_data.call.assert_not_awaited()
        self.assertEqual(self.agent.rounds, 2)

    async def test_recent_interest_requires_dated_facts_even_with_profile(self):
        self.run_data.q = "我最近关注什么？"
        llm = model()
        intent = json.loads(llm.responses[0].content)
        intent.update(
            task="近期关注",
            profile_keys=["interests"],
            recent_interest_days=7,
            explicit_personal_request=False,
            queries=[query(["text"])],
        )
        llm.responses[0] = AIMessage(content=json.dumps(intent))
        self.run_data.call.return_value = {"items": [], "count": 0, "articles": 0}
        chosen = await self.agent.select(llm, [])
        args = self.run_data.call.await_args_list[0].kwargs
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

    async def test_six_calls_in_two_batches_despite_excess_plan(self):
        def search(i):
            return {
                "tool": "search_memories",
                "filters": {"knowledge_level": "fact"},
                "query": f"项目{i}",
            }

        llm = model(
            queries=[search(i) for i in range(5)],
            follow={"queries": [search(0), search(4), search(5), search(6)]},
        )
        chosen = await self.agent.select(llm, [])
        self.assertEqual(
            [c.kwargs["query"] for c in self.run_data.call.await_args_list],
            [f"项目{i}" for i in range(6)],
        )
        self.assertEqual(self.agent.rounds, 2)
        self.assertEqual(self.agent.skipped, 1)
        self.assertEqual(len(self.agent.plan_ms), 2)
        self.assertFalse(chosen.complete)

    async def test_page_uses_second_batch_without_extra_planning(self):
        self.run_data.call.side_effect = [
            {"items": [], "cursor": [1, "a"]},
            {"items": [], "cursor": [2, "b"]},
        ]
        chosen = await self.agent.select(model(["text"], all_pages=True), [])
        self.assertEqual(len(self.agent.plan_ms), 1)
        self.assertEqual(self.agent.rounds, 2)
        self.assertEqual(self.run_data.call.await_args.kwargs["cursor"], [1, "a"])
        self.assertIn("明细尚未取全", chosen.missing)

    async def test_permission_limits_include_automatic_queries(self):
        self.run_data.level = 2
        llm = model(
            ["text"],
            explicit_personal_request=False,
            recent_interest_days=7,
            follow={"queries": [query(["text"])]},
        )
        await self.agent.select(llm, [])
        self.run_data.call.assert_awaited_once()
        self.assertEqual(
            self.run_data.call.await_args.kwargs["filters"],
            {"knowledge_level": "profile", "model_key": "preferences"},
        )

    async def test_lower_budget_and_no_unbounded_values(self):
        self.run_data.limits = RetrievalLimits(max_rounds=1, max_parallel_calls=1)
        agent = ContextAgent(self.run_data)
        await agent.select(
            model(
                profile_keys=["current_focus"], follow={"queries": [query(["text"])]}
            ),
            [],
        )
        self.assertEqual(len(agent.plan_ms), 1)
        self.assertEqual(agent.count, 1)
        for options in (
            {"max_rounds": 3},
            {"max_tool_calls": 7},
            {"max_parallel_calls": 5},
            {"max_followup_calls": 3},
        ):
            with self.assertRaises(ValueError):
                RetrievalLimits(**options)

    async def test_no_site_or_unauthorized_public_terms(self):
        sel = await self.agent.select(
            model(
                ["text"],
                needs_site_data=False,
                needs_web=True,
                web_terms=["vLLM", "private employee id"],
            ),
            [],
        )
        self.assertEqual(sel.web_terms, ["vLLM"])
        self.run_data.call.assert_not_awaited()
        self.assertEqual(self.agent.rounds, 0)

    async def test_malformed_followup_preserves_first_evidence(self):
        self.run_data.call.side_effect = [
            {
                "items": [
                    {
                        "kind": "profile",
                        "model_key": "identity_expertise",
                        "text": "工程师",
                        "refs": ["a"],
                    }
                ]
            },
            {"items": []},
            {"items": []},
            {"items": []},
        ]
        llm = model(profile_keys=["identity_expertise", "current_focus"])
        llm.responses[1] = AIMessage(content="invalid")
        selection = await self.agent.select(llm, [])
        self.assertEqual(selection.selected, ["K1"])
        self.assertFalse(selection.complete)
        self.assertEqual(len(self.agent.plan_ms), 2)
        self.assertEqual(self.agent.count, 4)

    async def test_parallel_checks_share_only_inflight_state(self):
        from example.remote import RemoteContext

        state = {
            "uid": "123456",
            "dataset": "extended",
            "version": "v1",
            "personalization": True,
            "now": "2026-12-21T13:00:00+08:00",
        }
        call = AsyncMock(return_value=state)
        context = RemoteContext(call, state)
        await asyncio.gather(context.verify(), context.verify(), context.verify())
        self.assertEqual(call.await_count, 1)
        call.return_value = {**state, "version": "v2"}
        with self.assertRaisesRegex(RuntimeError, "授权变化"):
            await context.verify()
        self.assertEqual(call.await_count, 2)
