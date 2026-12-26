"""Start the site API with PersonaInsight authentication and the local SDK."""

import os

from personainsight.core.config import configure
from personainsight.core.credentials import secret
from personainsight.core.resources import API_HOST, API_PORT
from personainsight.providers.memory.mem0.runtime import get_memory_instance


def create_app(*, extra_router=None, progress=None):
    configure()
    # A server process must never call itself through the remote client.
    os.environ["MEM0_SERVER_URL"] = ""
    secret("jwt.key")
    secret("server.key")
    from personainsight.repositories.database import initialize, legacy_files

    if legacy_files():
        raise RuntimeError(
            "发现旧数据，请先停服并运行 .venv/bin/python -m personainsight.migrations.migrate_sqlite"
        )
    if progress:
        progress("连接数据库，等待初始化锁并检查表版本")
    initialize()
    if progress:
        progress("数据库初始化完成，注册向量存储和 API 路由")
    get_memory_instance()
    from personainsight.api.application import build_app

    app = build_app()
    from personainsight.mcp import public
    from personainsight.observability import operations

    if progress:
        progress("注册 MCP 和健康检查接口")
    public.install(app, extra_router=extra_router)
    operations.install(app)
    return app


if __name__ == "__main__":
    os.umask(0o077)
    import uvicorn

    uvicorn.run(create_app(), host=API_HOST, port=API_PORT, access_log=False)
