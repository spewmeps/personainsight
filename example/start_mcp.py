"""Start or reuse the local API and verify its stateless JSON MCP endpoint."""

import argparse
import os

import httpx
from personainsight.core.credentials import RUNTIME
from personainsight.core.resources import SERVER_URL

from example.api_start import _probe, ensure_api


def check_mcp(client):
    client.headers["Accept"] = "application/json, text/event-stream"
    token = os.getenv("PERSONA_TOKEN")
    if token:
        if not token.isascii() or not token.isprintable() or " " in token:
            raise ValueError("PERSONA_TOKEN 格式无效")
        client.headers["Authorization"] = f"Bearer {token}"
    else:
        # tools/list only inspects permissions and never reads a user's data.
        client.headers["X-Persona-UID"] = "0"

    def request(method, request_id=None, **params):
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if request_id is not None:
            body["id"] = request_id
        response = client.post("/mcp", json=body)
        if response.status_code in (401, 403):
            raise PermissionError("MCP 鉴权失败，请检查 PERSONA_TOKEN 或工号模式")
        response.raise_for_status()
        if request_id is None:
            return
        data = response.json()
        if (
            not isinstance(data, dict)
            or data.get("id") != request_id
            or not isinstance(data.get("result"), dict)
        ):
            raise RuntimeError(f"MCP {method} 响应异常")
        return data["result"]

    def initialize():
        return request(
            "initialize",
            1,
            protocolVersion="2025-03-26",
            capabilities={},
            clientInfo={"name": "personainsight-check", "version": "1.0"},
        )

    try:
        info = initialize()
    except PermissionError:
        key = RUNTIME / "mcp.key"
        if token or not key.is_file() or os.getenv("MCP_CLIENTS"):
            raise
        del client.headers["X-Persona-UID"]
        client.headers["Authorization"] = f"Bearer {key.read_text().strip()}"
        info = initialize()
    if info.get("serverInfo", {}).get("name") != "PersonaInsight":
        raise RuntimeError("MCP 服务名称不匹配")
    client.headers["MCP-Protocol-Version"] = info["protocolVersion"]
    request("notifications/initialized")
    tools = request("tools/list", 2).get("tools")
    if not isinstance(tools, list) or not tools:
        raise RuntimeError("MCP 未返回可用工具，请检查工具权限")
    return ", ".join(tool["name"] for tool in tools)


def main():
    parser = argparse.ArgumentParser(
        description="后台启动、重启本机 MCP 或仅检查运行状态"
    )
    parser.add_argument(
        "action", choices=["start", "restart", "status"], nargs="?", default="start"
    )
    action = parser.parse_args().action
    try:
        with httpx.Client(base_url=SERVER_URL, timeout=5, trust_env=False) as client:
            if action != "status":
                ensure_api(
                    lambda message: print(message, flush=True),
                    restart=action == "restart",
                )
            else:
                state = _probe(client)
                if state != "就绪":
                    raise RuntimeError(f"后端{state}")
            names = check_mcp(client)
    except (RuntimeError, OSError, httpx.HTTPError, ValueError, KeyError) as exc:
        label = {
            "start": "启动或检查失败",
            "restart": "重启或检查失败",
            "status": "状态检查失败",
        }[action]
        raise SystemExit(f"MCP {label}（{SERVER_URL}/mcp）：{exc}") from None
    label = {"start": "启动成功，", "restart": "重启成功，", "status": ""}[action]
    print(f"MCP {label}运行正常  {SERVER_URL}/mcp")
    print(
        "鉴权检查："
        + (
            "工号模式"
            if "X-Persona-UID" in client.headers
            else "令牌模式（未验证工号可用）"
        )
    )
    print(f"可用工具：{names}")


if __name__ == "__main__":
    main()
