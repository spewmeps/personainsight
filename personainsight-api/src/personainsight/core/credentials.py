"""Local service credentials are generated once, never sent to the browser."""

import os
import secrets

from personainsight.core import resources
from personainsight.core.config import ROOT

SERVER_URL = resources.SERVER_URL
DASHBOARD_URL = resources.DASHBOARD_URL

RUNTIME = ROOT / ".runtime"


def secret(name):
    if name == "server.key" and os.getenv("MEM0_SERVER_KEY"):
        return os.environ["MEM0_SERVER_KEY"]
    if name == "jwt.key" and os.getenv("MEM0_JWT_SECRET"):
        return os.environ["MEM0_JWT_SECRET"]
    RUNTIME.mkdir(mode=0o711, exist_ok=True)
    path = RUNTIME / name
    if not path.exists():
        try:
            with os.fdopen(
                os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w"
            ) as f:
                f.write(secrets.token_urlsafe(36))
        except FileExistsError:
            pass
    value = path.read_text().strip()
    if not value:
        raise ValueError(f"Empty secret: {path}")
    return value


def service_env():
    os.environ.update(
        ADMIN_API_KEY=secret("server.key"),
        JWT_SECRET=secret("jwt.key"),
        AUTH_DISABLED="false",
        DASHBOARD_URL=DASHBOARD_URL,
    )
