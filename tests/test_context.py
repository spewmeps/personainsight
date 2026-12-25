"""Exercise the Context Agent's real LangGraph middleware without network calls."""

import json
from datetime import datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from backend.agent.context import ContextAgent, ToolInputError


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
            write=Mock(),
            call=AsyncMock(return_value={"items": []}),
        )
        self.agent = ContextAgent(self.run_data)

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
