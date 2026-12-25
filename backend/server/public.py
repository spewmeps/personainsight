"""Authenticated Streamable HTTP MCP and streaming Agent, scoped by server policy."""

import asyncio
import hmac
import json
import os
from collections import defaultdict, deque
from contextlib import asynccontextmanager, closing
from contextvars import ContextVar
from time import monotonic
from typing import Literal

from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers

from backend.common.config import ACCOUNTS, encode, number
from backend.common.telemetry import propagation
from backend.server.config import secret
from backend.server.mcp import create_server
from backend.sync.worker import Site

principal = ContextVar("mcp_principal")


def identities():
    # A token never accepts a user or dataset override from the caller.
    raw = os.getenv("MCP_CLIENTS")
    if not raw:
        return [(secret("mcp.key"), "zhang", "extended")]
    try:
        records = json.loads(raw)
        if not isinstance(records, list):
            raise ValueError
        result = []
        for record in records:
            token, user, data = (record[key] for key in ("token", "user", "dataset"))
            if (
                not isinstance(token, str)
                or len(token) < 32
                or not token.isascii()
                or any(c.isspace() for c in token)
                or not isinstance(user, str)
                or not (
                    user in ACCOUNTS
                    or (
                        data == "extended"
                        and user.isascii()
                        and user.isdecimal()
                        and len(user) <= 19
                    )
                )
                or data not in ("extended", "baseline")
                or any(token == item[0] for item in result)
            ):
                raise ValueError
            result.append((token, user, data))
        return result
    except (KeyError, TypeError, ValueError):
        raise ValueError("MCP_CLIENTS 需要唯一的长令牌和有效用户、数据集") from None


class ScopedAccess:
    def __init__(self, app, clients):
        self.app = app
        self.clients = clients
        self.requests = defaultdict(deque)
        self.limit = number("MCP_REQUESTS_PER_MINUTE", 120)
        self.slots = asyncio.Semaphore(number("MCP_CONCURRENCY", 8))

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] not in ("/mcp", "/v1/ask"):
            return await self.app(scope, receive, send)
        header = Headers(scope=scope).get("authorization", "").encode("latin-1")
        match = next(
            (
                (u, d)
                for key, u, d in self.clients
                if hmac.compare_digest(header, ("Bearer " + key).encode())
            ),
            None,
        )
        if not match:
            return await JSONResponse(
                {"error": "unauthorized"}, 401, headers={"WWW-Authenticate": "Bearer"}
            )(scope, receive, send)
        now = monotonic()
        recent = self.requests[match]
        while recent and recent[0] <= now - 60:
            recent.popleft()
        if len(recent) >= self.limit or self.slots.locked():
            return await JSONResponse(
                {"error": "busy"}, 429, headers={"Retry-After": "5"}
            )(scope, receive, send)
        recent.append(now)
        async with self.slots:
            token = principal.set(match)
            try:
                scope.setdefault("state", {})["auth_type"] = "scoped_client"
                await self.app(scope, receive, send)
            finally:
                principal.reset(token)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=4096)
    scope: Literal["site", "auto", "web"] = "site"
    level: int = Field(default=3, ge=0, le=3)


async def stream_answer(body: Question, request: Request):
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from backend.agent.runtime import Run
    from backend.common.resources import API_URL

    user, dataset = principal.get()
    headers = {"Authorization": request.headers["authorization"]}
    propagation.inject(headers)
    events = asyncio.Queue(maxsize=256)

    async def produce():
        try:
            async with (
                asyncio.timeout(number("AGENT_TIMEOUT", 300)),
                httpx.AsyncClient(
                    headers=headers, trust_env=False, timeout=180
                ) as client,
                streamable_http_client(API_URL + "/mcp", http_client=client) as (
                    rx,
                    tx,
                    _,
                ),
                ClientSession(rx, tx) as session,
            ):
                await session.initialize()
                site = await run_in_threadpool(Site, user, dataset)
                with closing(site.db), closing(site.engine):

                    def write(text):
                        events.put_nowait(("delta", {"text": text}))

                    run = Run(
                        session, site, body.question, body.level, body.scope, write
                    )
                    result = await run.workflow(None)
            await events.put(("done", {"answer": result.get("answer", "")}))
        except Exception:  # noqa: BLE001 - sanitize upstream failures
            await events.put(
                ("error", {"message": "问答失败，请检查画像发布状态和模型服务"})
            )

    async def generate():
        task = asyncio.create_task(produce())
        try:
            while True:
                event, data = await events.get()
                yield f"event: {event}\ndata: {encode(data)}\n\n"
                if event in ("done", "error"):
                    break
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def install(app):
    mcp = create_server(None)
    transport = mcp.streamable_http_app()
    app.router.routes.extend(transport.routes)
    app.add_api_route("/v1/ask", stream_answer, methods=["POST"], tags=["agent"])
    app.add_middleware(ScopedAccess, clients=identities())
    previous = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app):
        async with previous(app), mcp.session_manager.run():
            yield

    app.router.lifespan_context = lifespan
