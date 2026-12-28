"""Remote read tools for the demo. Use a service UID or a scoped token."""

import asyncio
import json
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from personainsight.core.config import TZ
from personainsight.tools.registry import MCP_TOOLS, READ

from example.agent.context import ToolInputError


class UserLookupError(LookupError):
    """No synchronized data for the requested user."""


async def mcp_call(session, name, args):
    reply = await session.call_tool(name, args)
    if reply.isError:
        message = reply.content[0].text
        if message.startswith("未找到工号 "):
            raise UserLookupError(message)
        if any(
            key in message
            for key in (
                "无效",
                "数量超限",
                "参数错误",
                "Invalid isoformat",
                "日期应晚于",
                "validation error",
            )
        ):
            raise ToolInputError(message[:200])
        raise RuntimeError(message)
    if reply.structuredContent is not None:
        return reply.structuredContent
    return json.loads(reply.content[0].text)


@asynccontextmanager
async def connect_tools(config, mode, *, uid=None):
    base = (
        os.getenv("PERSONA_URL") or config.get("base_url", "http://127.0.0.1:28888")
    ).rstrip("/")
    url = httpx.URL(base)
    if (
        not url.host
        or url.userinfo
        or url.query
        or url.fragment
        or not (
            url.scheme == "https"
            or (
                url.scheme == "http"
                and (uid is not None or url.host in {"127.0.0.1", "localhost", "::1"})
            )
        )
    ):
        raise ValueError("请检查服务根地址，跨主机使用令牌时必须使用 HTTPS")
    if uid is not None:
        headers = {"X-Persona-UID": uid}
    else:
        if config.get("require_uid", False):
            raise ValueError("请使用 --uid 指定要查询的用户 ID")
        key = config.get("token_env", "PERSONA_TOKEN")
        token = os.getenv(key)
        if not token or not token.isascii() or not token.isprintable() or " " in token:
            raise ValueError(f"请在环境变量 {key} 中配置有效的 MCP 令牌")
        headers = {"Authorization": "Bearer " + token}
    async with httpx.AsyncClient(
        headers=headers,
        trust_env=False,
        timeout=config.get("timeout_seconds", 180),
    ) as client:
        if mode == "direct":

            async def call(name, args):
                if name not in READ:
                    raise PermissionError("仅允许读取工具")
                response = await client.post(base + "/api/v1/tools/" + name, json=args)
                if response.status_code == 422:
                    try:
                        payload = response.json()
                    except ValueError:
                        payload = None
                    detail = (
                        payload.get("detail") if isinstance(payload, dict) else None
                    )
                    if isinstance(detail, str) and detail.startswith("未找到工号 "):
                        raise UserLookupError(detail)
                    raise ToolInputError("工具参数错误，请检查输入规范")
                response.raise_for_status()
                return response.json()

            yield call
            return
        if mode != "mcp":
            raise ValueError("未知远程调用模式")
        async with (
            streamable_http_client(base + "/mcp", http_client=client) as (rx, tx, _),
            ClientSession(rx, tx) as session,
        ):
            await session.initialize()

            async def call_mcp(name, args):
                if name not in READ:
                    raise PermissionError("仅允许读取工具")
                if name not in MCP_TOOLS:
                    raise ValueError("该工具仅支持 HTTP，请使用 --tool-mode direct")
                return await mcp_call(session, name, args)

            yield call_mcp


def agent_evidence(result, uid):
    """Mask the bound account in prose without rewriting source IDs or cursors."""
    digits = re.escape(str(uid))
    pattern = re.compile(
        rf"(?<![0-9]){digits}(?![0-9])"
        if len(str(uid)) >= 6
        else rf"(?<=工号)\s*{digits}(?![0-9])"
    )

    def mask(value):
        if isinstance(value, str):
            return pattern.sub("[已隐藏]", value)
        if isinstance(value, list):
            return [mask(item) for item in value]
        if isinstance(value, dict):
            return {key: mask(item) for key, item in value.items()}
        return value

    prose = {"text", "quotes", "title_at_event", "sources", "topic"}
    return {
        **result,
        "items": [
            {k: mask(v) if k in prose else v for k, v in row.items()}
            for row in result["items"]
        ],
    }


class RemoteContext:
    """Only retain evidence handles returned by the scoped retrieval tools."""

    def __init__(self, call, state):
        self.call = call
        self._subject = (state["uid"], state["dataset"])
        self.uid = state["uid"]
        self.now = datetime.fromisoformat(state["now"]).astimezone(TZ)
        self.today = self.now.replace(hour=0, minute=0, second=0, microsecond=0)
        self.version = state["version"]
        self.enabled = state["personalization"]
        self.articles = {}
        self.refs = set()
        self._checking = None

    async def verify(self):
        # Share only a request already in flight, never a completed state snapshot.
        if self._checking is None or self._checking.done():
            self._checking = asyncio.create_task(self.call("get_agent_state", {}))
        state = await self._checking
        if (
            state["uid"],
            state["dataset"],
            state["version"],
            state["personalization"],
        ) != (*self._subject, self.version, self.enabled):
            raise RuntimeError("远程数据或授权变化，请重试")

    async def retrieve(self, name, args):
        result = await self.call(name, args)
        if result["version"] != self.version:
            raise RuntimeError("远程数据版本变化，请重试")
        result = agent_evidence(result, self._subject[0])
        for row in result["items"]:
            self.refs.update(row["refs"])
            if row.get("article_id") and row.get("title_at_event"):
                self.articles[row["article_id"]] = {"title": row["title_at_event"]}
        return result
