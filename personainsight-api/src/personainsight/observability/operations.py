"""HTTP probes and Prometheus exposition without user data or request bodies."""

import hmac
import os
from collections import Counter
from pathlib import Path
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.datastructures import MutableHeaders

from personainsight.core.credentials import secret
from personainsight.repositories.database import SCHEMA_VERSION, transaction

counts = Counter()


class Telemetry:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in (
            "/health",
            "/ready",
            "/metrics",
        ):
            return await self.app(scope, receive, send)
        started = monotonic()
        status = 500
        trace = uuid4().hex
        scope.setdefault("state", {})["trace"] = trace

        async def respond(message):
            nonlocal status, trace
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                trace = headers.setdefault("X-Request-ID", trace)
            await send(message)

        try:
            await self.app(scope, receive, respond)
        finally:
            elapsed = monotonic() - started
            counts[status] += 1
            counts["elapsed"] += elapsed


def install(app):
    app.add_middleware(Telemetry)

    @app.get("/health", include_in_schema=False)
    def health():
        return {"status": "ok"}

    @app.get("/ready", include_in_schema=False)
    def ready():
        marker = os.getenv("BACKEND_READY_FILE")
        if marker and not Path(marker).exists():
            return JSONResponse({"status": "starting"}, 503)
        try:
            with transaction() as c:
                c.execute("SELECT max(version) FROM spark_persona_core_schema_version")
                if c.fetchone()[0] == SCHEMA_VERSION:
                    return {"status": "ready"}
        except Exception:  # noqa: BLE001 - probes disclose no database details
            return JSONResponse({"status": "unavailable"}, 503)
        return JSONResponse({"status": "unavailable"}, 503)

    @app.get("/metrics", include_in_schema=False)
    def metrics(request: Request):
        token = os.getenv("METRICS_TOKEN") or secret("metrics.key")
        if not hmac.compare_digest(
            request.headers.get("authorization", "").encode(),
            ("Bearer " + token).encode(),
        ):
            raise HTTPException(401)
        with transaction() as c:
            c.execute(
                "SELECT state,count(*) FROM spark_persona_core_schedule_queue WHERE tenant_id=%s GROUP BY state",
                (os.getenv("MEM0_TENANT", "demo"),),
            )
            queued = dict(c)
        from personainsight.tools.registry import counts as calls

        snapshot = counts.copy()
        lines = [
            f'persona_http_requests_total{{status="{k}"}} {v}'
            for k, v in snapshot.items()
            if isinstance(k, int)
        ]
        lines.append(f"persona_http_duration_seconds_sum {snapshot['elapsed']}")
        for (name, result), total in calls.copy().items():
            lines.append(
                f'persona_tool_calls_total{{tool="{name}",result="{result}"}} {total}'
            )
        from personainsight.observability import mcp_calls

        for (name, result), total in mcp_calls.outcomes.copy().items():
            lines.append(
                f'persona_mcp_calls_total{{tool="{name}",result="{result}"}} {total}'
            )
        for name, value in mcp_calls.snapshot().items():
            lines.append(
                f"persona_mcp_monitor_{name} {int(value) if isinstance(value, bool) else value}"
            )
        for state in ("running", "queued", "failed"):
            lines.append(
                f'persona_profile_jobs{{state="{state}"}} {queued.get(state, 0)}'
            )
        return PlainTextResponse("\n".join(lines) + "\n")
