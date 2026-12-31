from contextlib import asynccontextmanager

from personainsight.api.v1.tools import router
from personainsight.mcp.auth import ScopedAccess, identities
from personainsight.mcp.server import create_server
from personainsight.observability.mcp_calls import monitoring


def install(app, *, extra_router=None):
    mcp = create_server(None)
    transport = mcp.streamable_http_app()
    app.router.routes.extend(transport.routes)
    app.include_router(router)
    scoped_paths = set()
    if extra_router is not None:
        app.include_router(extra_router)
        scoped_paths = {route.path for route in extra_router.routes}
    app.add_middleware(ScopedAccess, clients=identities(), scoped_paths=scoped_paths)
    previous = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app):
        with monitoring():
            async with previous(app), mcp.session_manager.run():
                yield

    app.router.lifespan_context = lifespan
