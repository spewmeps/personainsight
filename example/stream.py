"""Local-only SSE compatibility endpoint for Agent debugging."""

import asyncio
from contextlib import closing
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from personainsight.core.config import encode, number
from personainsight.observability.telemetry import propagation
from personainsight.services.site import Site
from personainsight.tools.registry import principal
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

router = APIRouter(tags=["agent"])


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=4096)
    scope: Literal["site", "auto", "web"] = "site"
    level: int = Field(default=3, ge=0, le=3)


@router.post("/v1/ask")
async def stream_answer(body: Question, request: Request):
    import httpx
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    from personainsight.core.resources import API_URL

    from example.agent.runtime import Run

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
