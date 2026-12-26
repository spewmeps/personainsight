"""Local API with the original Agent SSE route, never copied into the image."""

import os
import sys


def report(message):
    print(f"[demo-api] {message}", flush=True)


def failure(kind, error, traceback):
    # The parent only relays our tagged messages, never raw exception text.
    detail = kind.__name__
    if isinstance(error, ModuleNotFoundError):
        detail += f" 缺少模块 {error.name}"
    elif getattr(error, "sqlstate", None):
        detail += f" SQLSTATE={error.sqlstate}"
    report(f"启动异常 {detail}，详细堆栈见 .runtime/mem0.log")
    sys.__excepthook__(kind, error, traceback)


if __name__ == "__main__":
    os.environ["PERSONA_DEMO"] = "1"
    os.umask(0o077)
    sys.excepthook = failure
    report("加载 Uvicorn 和 Python 依赖")
    import uvicorn
    from personainsight.api.http_api import create_app
    from personainsight.core.resources import API_HOST, API_PORT

    report("加载 Demo 路由")
    from example.stream import router

    if API_HOST != "127.0.0.1":
        raise SystemExit("本地 Agent 调试要求 MEM0_API_HOST=127.0.0.1")
    report("校验模型配置和服务凭据")
    app = create_app(extra_router=router, progress=report)
    from auth import require_admin
    from fastapi import Depends, HTTPException
    from server_state import get_memory_instance

    @app.delete("/site/experiments/{subject}", dependencies=[Depends(require_admin)])
    def clear_experiment(subject: str):
        import re

        from mem0.memory.main import _build_session_scope

        if not re.fullmatch("infer-[0-9a-f]{32}", subject):
            raise HTTPException(400, "Invalid experiment")
        memory = get_memory_instance()
        memory.db.clear_session(_build_session_scope({"user_id": subject}))
        return {"cleared": True}

    report(f"启动 Uvicorn，准备监听 {API_HOST}:{API_PORT}")
    uvicorn.run(
        app,
        host=API_HOST,
        port=API_PORT,
        access_log=False,
    )
