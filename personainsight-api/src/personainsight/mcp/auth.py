"""Service UID and scoped Bearer access to tools."""

import hmac
import json
import os

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

from personainsight.core.config import ACCOUNTS, valid_subject
from personainsight.core.credentials import secret
from personainsight.core.resources import flag
from personainsight.tools.registry import READ, TOOLS, allowed, principal


def identities():
    # A token never accepts a user or dataset override from the caller.
    raw = os.getenv("MCP_CLIENTS")
    if not raw:
        return [(secret("mcp.key"), "zhang", "extended", READ)] if ACCOUNTS else []
    try:
        records = json.loads(raw)
        if not isinstance(records, list):
            raise TypeError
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
                raise TypeError
            names = record.get("tools", list(READ))
            if not isinstance(names, list) or not set(names) <= TOOLS.keys():
                raise TypeError
            result.append((token, user, data, frozenset(names)))
        return result
    except (KeyError, TypeError, ValueError):
        raise ValueError("MCP_CLIENTS 需要唯一的长令牌和有效用户、数据集") from None


class ScopedAccess:
    def __init__(self, app, clients, scoped_paths=()):
        self.scoped_paths = scoped_paths
        self.app = app
        self.clients = clients
        self.uid_enabled = flag("MCP_UID_ENABLED", False)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not (
            scope["path"] == "/mcp"
            or scope["path"] == "/api/v1/tools"
            or scope["path"].startswith("/api/v1/tools/")
            or scope["path"] in self.scoped_paths
        ):
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        uids = headers.getlist("x-persona-uid")
        if uids:
            if (
                not self.uid_enabled
                or scope["path"] in self.scoped_paths
                or "authorization" in headers
                or "origin" in headers
            ):
                return await JSONResponse({"error": "uid_access_denied"}, 403)(
                    scope, receive, send
                )
            uid = uids[0]
            if len(uids) != 1 or not (
                uid.isascii() and uid.isdecimal() and len(uid) <= 19
            ):
                return await JSONResponse({"error": "invalid_uid"}, 400)(
                    scope, receive, send
                )
            grants = READ if scope["path"] == "/mcp" else frozenset(TOOLS)
            match = (uid, "extended", grants)
        else:
            header = headers.get("authorization", "").encode("latin-1")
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
        token = principal.set(match[:2])
        permissions = allowed.set(match[2])
        try:
            scope.setdefault("state", {})["auth_type"] = (
                "service_uid" if uids else "scoped_client"
            )
            await self.app(scope, receive, send)
        finally:
            allowed.reset(permissions)
            principal.reset(token)
