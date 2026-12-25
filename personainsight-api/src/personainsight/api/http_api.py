"""Start the site API with the pinned, unmodified upstream Mem0 handlers."""

import os

from personainsight.core.config import configure
from personainsight.core.credentials import service_env
from personainsight.core.resources import API_HOST, API_PORT
from personainsight.providers.memory.mem0.upstream import install_handlers


def create_app(*, extra_router=None):
    configure()
    service_env()
    # Upstream uses absolute imports for db and server_state. Resolve these two
    # deployment dependencies locally, then load all other modules upstream.
    install_handlers()
    from personainsight.providers.memory.mem0 import history
    from personainsight.providers.vector_store import register
    from personainsight.repositories.database import initialize, legacy_files

    if legacy_files():
        raise RuntimeError(
            "发现旧数据，请先停服并运行 .venv/bin/python -m personainsight.migrations.migrate_sqlite"
        )
    initialize()
    history.register()
    register()
    from personainsight.api.application import app
    from personainsight.mcp import public
    from personainsight.observability import operations

    public.install(app, extra_router=extra_router)
    operations.install(app)
    return app


if __name__ == "__main__":
    os.umask(0o077)
    import uvicorn

    uvicorn.run(create_app(), host=API_HOST, port=API_PORT, access_log=False)
