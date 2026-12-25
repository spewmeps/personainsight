"""Runtime addresses shared by CLI, HTTP clients, server and local launchers."""

import os
from ipaddress import IPv4Address
from urllib.parse import urlsplit

from personainsight.core.config import number


def flag(key, default=True):
    value = os.getenv(key, "1" if default else "0").lower()
    if value not in ("1", "true", "0", "false"):
        raise ValueError(f"{key} 只支持 1、0、true、false")
    return value in ("1", "true")


def host(key):
    value = os.getenv(key, "127.0.0.1")
    return "127.0.0.1" if value == "localhost" else str(IPv4Address(value))


def origin(key, default):
    value = (os.getenv(key) or default).rstrip("/")
    url = urlsplit(value)
    if (
        url.scheme not in ("http", "https")
        or not url.hostname
        or url.username is not None
        or url.path
        or url.query
        or url.fragment
        or any(c.isspace() or not c.isprintable() for c in value)
        or url.port == 0
    ):
        raise ValueError(f"{key} 应为不含凭据、路径和参数的 HTTP(S) 服务地址")
    return value


def local_url(hostname, port):
    return f"http://{'127.0.0.1' if hostname == '0.0.0.0' else hostname}:{port}"


API_HOST = host("MEM0_API_HOST")
API_PORT = number("MEM0_API_PORT", 28888)
DASHBOARD_HOST = host("MEM0_DASHBOARD_HOST")
DASHBOARD_PORT = number("MEM0_DASHBOARD_PORT", 28999)
DB_PORT = number("MEM0_DB_PORT", 25432, 65534)
API_URL = local_url(API_HOST, API_PORT)
SERVER_URL = origin("MEM0_SERVER_URL", API_URL)
DASHBOARD_LOCAL_URL = local_url(DASHBOARD_HOST, DASHBOARD_PORT)
DASHBOARD_URL = origin("DASHBOARD_URL", DASHBOARD_LOCAL_URL)
