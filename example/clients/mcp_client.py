"""List permitted tools and optionally call one over Streamable HTTP."""

import asyncio
import json
import os
import sys
from getpass import getpass

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():
    token = os.getenv("PERSONA_TOKEN") or getpass("MCP token: ")
    base = os.getenv("PERSONA_URL", "http://127.0.0.1:28888").rstrip("/")
    async with (
        httpx.AsyncClient(
            headers={"Authorization": "Bearer " + token}, trust_env=False, timeout=180
        ) as client,
        streamable_http_client(base + "/mcp", http_client=client) as (rx, tx, _),
        ClientSession(rx, tx) as session,
    ):
        await session.initialize()
        if len(sys.argv) == 1:
            for tool in (await session.list_tools()).tools:
                print(tool.name, tool.description)
            return
        params = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
        response = await session.call_tool(sys.argv[1], params)
        print(response.content[0].text)
        if response.isError:
            raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
