"""Start the site API with the pinned, unmodified upstream Mem0 handlers."""

import os
import sys

from src.common.config import ROOT, configure
from src.common.resources import API_HOST, API_PORT
from src.server.config import service_env
from src.server.upstream import server_archive


def create_app():
    configure()
    service_env()
    # Upstream uses absolute imports for db and server_state. Resolve these two
    # deployment dependencies locally, then load all other modules upstream.
    sys.path[:0] = [str(ROOT / "src/server/adapters"), str(server_archive())]
    from src.server import history
    from src.server.opengauss_store import register
    from src.storage.database import initialize, legacy_files

    if legacy_files():
        raise RuntimeError(
            "发现旧数据，请先停服并运行 .venv/bin/python migrate_sqlite.py"
        )
    initialize()
    history.register()
    register()
    from src.server.api import app

    from src.server import public, operations
    public.install(app)
    operations.install(app)
    return app


if __name__ == "__main__":
    os.umask(0o077)
    import uvicorn

    uvicorn.run(create_app(), host=API_HOST, port=API_PORT, access_log=False)
