"""Local request middleware. Persist the original log and its context atomically."""

import logging
import os
import re
import time
from uuid import uuid4

import main as upstream
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.requests import Request

from personainsight.api.request_payload import Capture, eligible
from personainsight.repositories.database import transaction


def persist(request, status, elapsed, trace, capture=None):
    auth = getattr(request.state, "auth_type", "none")
    subject = getattr(request.state, "site_subject", None)
    task = None
    if auth == "admin_api_key":
        subject = subject or request.headers.get("X-Site-Subject")
        task = request.headers.get("X-Site-Task")
    match = re.fullmatch(
        r"(\d+)-(extended|baseline)-[a-f0-9]{16}",
        subject if isinstance(subject, str) else "",
    )
    if not match:
        subject = None
    if not re.fullmatch("[a-f0-9]{64}", task or ""):
        task = None
    path = request.url.path
    action = (
        "同步"
        if task
        else {"DELETE": "删除", "PUT": "更新", "PATCH": "更新"}.get(
            request.method,
            "写入"
            if request.method == "POST"
            and path in ("/memories", "/site/index/documents")
            else "查询",
        )
    )
    rid = str(uuid4())
    try:
        with transaction() as cur:
            cur.execute(
                """INSERT INTO spark_persona_core_audit_request_log(id,method,path,status_code,latency_ms,auth_type,created_at)
                VALUES(%s,%s,%s,%s,%s,%s,current_timestamp)""",
                (rid, request.method, path, status, elapsed, auth),
            )
            cur.execute(
                """INSERT INTO spark_persona_core_audit_request_context(request_id,trace_id,subject,business_user_id,dataset,request_type,task_id)
                VALUES(%s,%s,%s,%s,%s,%s,%s)""",
                (
                    rid,
                    trace,
                    subject,
                    match[1] if match else None,
                    match[2] if match else None,
                    action,
                    task,
                ),
            )
            if (
                capture
                and auth in ("bearer", "api_key", "admin_api_key")
                and status not in (401, 403, 422)
            ):
                try:
                    inputs, outputs = capture.previews(request)
                    inputs.encode()
                    outputs.encode()
                except (ValueError, RecursionError):
                    return
                cur.execute(
                    """INSERT INTO spark_persona_core_audit_request_payload(request_id,tenant_id,request_input,response_output)
                    VALUES(%s,%s,%s,%s)""",
                    (rid, os.getenv("MEM0_TENANT", "demo"), inputs, outputs),
                )
    except Exception:
        logging.getLogger(__name__).exception("Unable to record request")


class RequestLogMiddleware:
    """Observe ASGI chunks without consuming, replaying or changing the body."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if scope["path"] in ("/health", "/ready", "/metrics"):
            return await self.app(scope, receive, send)
        request = Request(scope)
        trace = upstream.new_request_id()
        token = upstream.request_id_var.set(trace)
        started = time.perf_counter()
        status = 500
        log = upstream._should_log_request(request)
        capture = Capture() if log and eligible(request) else None

        async def incoming():
            message = await receive()
            if capture:
                capture.receive(message)
            return message

        async def finish():
            nonlocal log
            if not log:
                return
            log = False
            await run_in_threadpool(
                persist,
                request,
                status,
                round((time.perf_counter() - started) * 1000, 2),
                trace,
                capture,
            )

        async def outgoing(message):
            nonlocal status
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["X-Request-ID"] = trace
                status = message["status"]
            if capture:
                capture.send(message)
            if message["type"] == "http.response.body" and not message.get("more_body"):
                await finish()
            await send(message)

        try:
            await self.app(scope, incoming, outgoing)
        finally:
            upstream.request_id_var.reset(token)
            await finish()
