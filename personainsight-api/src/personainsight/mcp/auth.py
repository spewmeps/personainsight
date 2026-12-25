"""Bearer credentials, per-client grants and request limits."""

import asyncio
import hmac
import json
import os
from collections import defaultdict, deque
from time import monotonic

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

from personainsight.core.config import ACCOUNTS, number, valid_subject
from personainsight.core.credentials import secret
from personainsight.tools.registry import READ, TOOLS, allowed, principal


def identities():
    # A token never accepts a user or dataset override from the caller.
    raw = os.getenv("MCP_CLIENTS")
    if not raw:
        return [(secret("mcp.key"), "zhang", "extended", READ)] if ACCOUNTS else []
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
                or not valid_subject(user, data)
                or any(token == item[0] for item in result)
            ):
                raise ValueError
            names = record.get("tools", list(READ))
            if not isinstance(names, list) or not set(names) <= TOOLS.keys():
                raise ValueError
            result.append((token, user, data, frozenset(names)))
        return result
    except (KeyError, TypeError, ValueError):
        raise ValueError("MCP_CLIENTS 需要唯一的长令牌和有效用户、数据集") from None


class ScopedAccess:
    def __init__(self, app, clients, scoped_paths=()):
        self.scoped_paths = scoped_paths
        self.app = app
        self.clients = clients
        self.requests = defaultdict(deque)
        self.limit = number("MCP_REQUESTS_PER_MINUTE", 120)
        self.slots = asyncio.Semaphore(number("MCP_CONCURRENCY", 8))

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not (
            scope["path"] == "/mcp"
            or scope["path"] == "/api/v1/tools"
            or scope["path"].startswith("/api/v1/tools/")
            or scope["path"] in self.scoped_paths
        ):
            return await self.app(scope, receive, send)
        header = Headers(scope=scope).get("authorization", "").encode("latin-1")
        match = next(
            (
                (u, d, names)
                for key, u, d, names in self.clients
                if hmac.compare_digest(header, ("Bearer " + key).encode())
            ),
            None,
        )
        if not match:
            return await JSONResponse(
                {"error": "unauthorized"}, 401, headers={"WWW-Authenticate": "Bearer"}
            )(scope, receive, send)
        now = monotonic()
        recent = self.requests[match[:2]]
        while recent and recent[0] <= now - 60:
            recent.popleft()
        if len(recent) >= self.limit or self.slots.locked():
            return await JSONResponse(
                {"error": "busy"}, 429, headers={"Retry-After": "5"}
            )(scope, receive, send)
        recent.append(now)
        async with self.slots:
            token = principal.set(match[:2])
            permissions = allowed.set(match[2])
            try:
                scope.setdefault("state", {})["auth_type"] = "scoped_client"
                await self.app(scope, receive, send)
            finally:
                allowed.reset(permissions)
                principal.reset(token)
