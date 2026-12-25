"""Local API with the original Agent SSE route, never copied into the image."""

import os

if __name__ == "__main__":
    os.environ["PERSONA_DEMO"] = "1"
    os.umask(0o077)
    import uvicorn
    from personainsight.api.http_api import create_app
    from personainsight.core.resources import API_HOST, API_PORT

    from example.stream import router

    if API_HOST != "127.0.0.1":
        raise SystemExit("本地 Agent 调试要求 MEM0_API_HOST=127.0.0.1")
    app = create_app(extra_router=router)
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

    uvicorn.run(
        app,
        host=API_HOST,
        port=API_PORT,
        access_log=False,
    )
