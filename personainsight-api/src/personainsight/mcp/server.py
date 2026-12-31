"""MCP exposes its own read-only catalog for both HTTP streaming and stdio."""

import os

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import Tool

from personainsight.core.config import configure
from personainsight.observability.mcp_calls import monitoring
from personainsight.services.site import Site
from personainsight.tools import registry

MCP_CATALOG = registry.MCP_TOOLS & registry.READ


class ToolServer(FastMCP):
    def __init__(self, site, **kwargs):
        self.site = site
        super().__init__("PersonaInsight", **kwargs)

    async def list_tools(self):
        return [
            Tool(**entry) for entry in registry.describe(self.site, catalog=MCP_CATALOG)
        ]

    async def call_tool(self, name, arguments):
        return await registry.invoke(
            name, arguments, self.site, catalog=MCP_CATALOG, mcp=True
        )


def create_server(site: Site | None) -> FastMCP:
    return ToolServer(
        site,
        log_level="WARNING",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[
                "localhost:*",
                "127.0.0.1:*",
                "backend:8000",
                *os.getenv("MCP_ALLOWED_HOSTS", "").split(),
            ],
            allowed_origins=os.getenv("MCP_ALLOWED_ORIGINS", "").split(),
        ),
    )


def run():
    configure()
    site = Site(os.environ["SITE_USER"], os.environ["SITE_DATASET"])
    try:
        with monitoring():
            create_server(site).run(transport="stdio")
    finally:
        site.engine.close()
        site.db.close()
