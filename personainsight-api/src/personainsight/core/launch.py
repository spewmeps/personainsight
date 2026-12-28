"""Export only non-secret launch parameters to bash. Never source a dotenv file."""

import os
import sys

from personainsight.core import resources as r
from personainsight.core.config import configure, seconds


def settings(service):
    if service == "opensearch":
        http = r.number("OPENSEARCH_PORT", 19200)
        transport = r.number("OPENSEARCH_TRANSPORT_PORT", 19300)
        if http == transport:
            raise ValueError("OpenSearch 两个端口不能相同")
        return {"OPENSEARCH_PORT": http, "OPENSEARCH_TRANSPORT_PORT": transport}
    external = bool(os.getenv("MEM0_DB_DSN"))
    if service == "db":
        if external:
            raise ValueError("已配置外部数据库，跳过本地 openGauss")
        return {
            "MEM0_DB_PORT": r.DB_PORT,
            "MEM0_DB_NAME": r.DB_NAME,
            "MEM0_DB_USER": r.DB_USER,
            "MEM0_DB_SCHEMA": r.DB_SCHEMA,
            "MEM0_SPARK_SCHEMA": r.SPARK_SCHEMA,
        }
    values = {
        "MEM0_DASHBOARD_HOST": r.DASHBOARD_HOST,
        "MEM0_DASHBOARD_PORT": r.DASHBOARD_PORT,
        "DASHBOARD_URL": r.DASHBOARD_URL,
        "API_INTERNAL_URL": r.SERVER_URL,
    }
    if service == "dashboard":
        return values
    api = r.flag("MEM0_AUTO_API")
    dashboard = r.flag("MEM0_AUTO_DASHBOARD")
    worker = r.flag("MEM0_AUTO_WORKER")
    db = not external and r.flag("MEM0_AUTO_DB")
    if api and r.SERVER_URL != r.API_URL:
        raise ValueError("使用远程 MEM0_SERVER_URL 时请设置 MEM0_AUTO_API=0")
    if worker and r.SERVER_URL != r.API_URL and not os.getenv("MEM0_SERVER_KEY"):
        raise ValueError("远程 Worker 需要 MEM0_SERVER_KEY")
    ports = [r.DB_PORT, r.DB_PORT + 1] if db else []
    if api:
        ports.append(r.API_PORT)
    if dashboard:
        ports.append(r.DASHBOARD_PORT)
    if len(set(ports)) != len(ports):
        raise ValueError("本地启动服务端口冲突，openGauss 还会占用相邻端口")
    if api or worker:
        configure()
    if worker:
        from personainsight.workers.pools import Limits

        Limits.load()
        seconds("MEM0_WORKER_INTERVAL", 3)
        seconds("MEM0_AUDIT_INTERVAL", 3600)
    return dict(
        values,
        START_DB=int(db),
        START_API=int(api),
        START_DASHBOARD=int(dashboard),
        START_WORKER=int(worker),
        BOOTSTRAP=int(r.flag("MEM0_BOOTSTRAP_ADMIN")),
        START_TIMEOUT=r.number("MEM0_START_TIMEOUT", 300),
        DASHBOARD_LOCAL_URL=r.DASHBOARD_LOCAL_URL,
    )


if __name__ == "__main__":
    try:
        for key, value in settings(sys.argv[1]).items():
            print(f"{key}={value}")
    except (ValueError, OSError) as exc:
        sys.exit(f"配置错误，请检查根目录 .env。{exc}")
