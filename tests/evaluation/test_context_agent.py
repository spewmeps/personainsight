"""Exercise the standalone LangChain graph with scripted model and MCP replies."""

import asyncio
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from example.context_agent import run_context_agent


class Planner(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def turn(*calls):
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call-{i}"}
            for i, (name, args) in enumerate(calls)
        ],
    )


def query(level, **args):
    name = "search_memories" if "query" in args else "query_user_data"
    return name, {"filters": {"knowledge_level": level}, **args}


def select(*keys):
    return turn(("ContextSelection", {"selected": list(keys), "missing": []}))


class ContextAgentTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.model = self.enterContext(patch("example.context_agent.model"))
        self.connect = self.enterContext(patch("example.context_agent.connect_tools"))
        self.remote = AsyncMock(side_effect=self.reply)
        self.connect.return_value.__aenter__.return_value = self.remote
        self.state = {
            "uid": "100001",
            "dataset": "extended",
            "version": 1,
            "now": "2026-12-22T10:00:00+08:00",
            "personalization": True,
        }
        self.calls = []
        self.active = self.peak = 0

    async def reply(self, name, args):
        if name == "get_agent_state":
            return self.state
        self.active += 1
        self.peak = max(self.peak, self.active)
        await asyncio.sleep(0.001)
        self.active -= 1
        self.calls.append((name, args))
        level = args["filters"]["knowledge_level"]
        row = {
            "kind": level,
            "memory_id": level,
            "refs": [],
            "text": level + "原文\n第二行",
        }
        if level == "profile":
            row["model_key"] = "interests"
        return {
            "version": 1,
            "items": [row] if args.get("limit") != 0 else [],
            "count": 7,
        }

    async def run_agent(self, *turns, needed=True):
        self.model.return_value = Planner(
            responses=[turn(("ContextDecision", {"needs_context": needed})), *turns]
        )
        return await run_context_agent("100001", "结合我的工作和最近的行为推荐文章")

    async def test_skip(self):
        result = await self.run_agent(needed=False)
        self.assertFalse(result["needs_context"])
        self.connect.assert_not_called()

    async def test_parallel(self):
        result = await self.run_agent(
            turn(
                query("fact", start="2026-12-16", end="2026-12-23"),
                query("observation", query="近期兴趣", temporal_mode="recent"),
                query("memory", query="工作"),
                query(
                    "profile",
                    filters={
                        "knowledge_level": "profile",
                        "IN": {"model_key": ["interests"]},
                    },
                    fields=["model_key", "text"],
                ),
            ),
            select("K1", "K2", "K3", "K4"),
        )
        self.assertEqual(self.peak, 4)
        self.assertEqual(
            result["knowledge_levels"], ["fact", "memory", "observation", "profile"]
        )
        for level, rows in result["context"].items():
            self.assertEqual(rows[0]["text"], level + "原文\n第二行")
            self.assertNotIn("memory_id", rows[0])
        self.assertEqual(result["stats"], {"tool_calls": 4, "retrieval_rounds": 1})

    async def test_followup_and_dedup(self):
        first = query("memory", query="项目")
        result = await self.run_agent(
            turn(first), turn(first, query("profile")), select("K2")
        )
        self.assertEqual(result["knowledge_levels"], ["profile"])
        self.assertEqual(result["stats"], {"tool_calls": 2, "retrieval_rounds": 2})

    async def test_count_only(self):
        result = await self.run_agent(
            turn(query("fact", limit=0, group_by="day")), select("K1")
        )
        self.assertEqual(result["fact_pages"][0]["count"], 7)
        self.assertEqual(result["knowledge_levels"], ["fact"])
        self.assertEqual(result["context"]["fact"], [])

    async def test_disabled(self):
        self.state["personalization"] = False
        self.assertEqual((await self.run_agent())["status"], "disabled")
        self.remote.assert_awaited_once_with("get_agent_state", {})

    async def test_unknown_evidence(self):
        with self.assertRaisesRegex(ValueError, "证据编号"):
            await self.run_agent(turn(query("memory")), select("K5"))

    async def test_budget(self):
        queries = [query("memory", query=str(i)) for i in range(8)]
        result = await self.run_agent(
            turn(*queries[:5]), turn(*queries[5:]), select("K1")
        )
        self.assertEqual(len(self.calls), 6)
        self.assertEqual(result["stats"]["tool_calls"], 6)

    async def test_invalid_arguments(self):
        result = await self.run_agent(
            turn(query("memory", uid="999"), query("invalid")), select()
        )
        self.assertEqual(result["stats"]["tool_calls"], 0)
        self.assertEqual(self.calls, [])

    async def test_changed_version(self):
        self.remote.side_effect = [self.state, {**self.state, "version": 2}]
        with self.assertRaisesRegex(RuntimeError, "授权变化"):
            await self.run_agent(turn(query("profile")), select())
