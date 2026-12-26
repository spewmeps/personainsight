"""Initialize a local console once, without changing existing accounts."""

import os
from urllib.parse import urlsplit

import httpx

from personainsight.core.credentials import SERVER_URL, secret
from personainsight.core.resources import API_PORT, flag


def register_initial_admin(client, progress):
    def needs_setup():
        return client.get("/auth/setup-status").raise_for_status().json()["needsSetup"]

    skipped = "控制台已有账号，跳过初始化，原账号和密码保持不变"
    if not needs_setup():
        progress(skipped)
        return
    name = os.getenv("ADMIN_USERNAME", "").strip() or "admin"
    email = os.getenv("ADMIN_EMAIL", "").strip() or "admin@example.com"
    password = os.getenv("ADMIN_PASSWORD")
    if password and (
        not password.strip() or len(password) < 8 or len(password.encode()) > 72
    ):
        raise ValueError("ADMIN_PASSWORD 至少 8 个字符且不超过 72 字节，不能全为空白")
    response = client.post(
        "/auth/register",
        json={
            "name": name,
            "email": email,
            "password": password or secret("dashboard.password"),
        },
    )
    # A concurrent startup may have completed registration after our check.
    if response.status_code == 403 and not needs_setup():
        progress(skipped)
        return
    if response.status_code == 422:
        raise ValueError(
            "管理员注册参数无效，请核对 ADMIN_EMAIL、ADMIN_USERNAME 和 ADMIN_PASSWORD"
        )
    response.raise_for_status()
    source = "ADMIN_PASSWORD" if password else ".runtime/dashboard.password"
    progress(f"已初始化控制台管理员，登录邮箱 {email}，初始密码来源 {source}")


def bootstrap_admin(progress=print):
    if not flag("MEM0_BOOTSTRAP_ADMIN"):
        progress("已关闭管理员自动初始化，首次使用请访问控制台 /setup")
        return
    url = urlsplit(SERVER_URL)
    if (
        url.scheme != "http"
        or url.hostname not in ("localhost", "127.0.0.1")
        or (url.port or 80) != API_PORT
    ):
        progress("跳过远程 API 的管理员初始化，请在后端所在环境配置")
        return
    with httpx.Client(base_url=SERVER_URL, trust_env=False, timeout=15) as client:
        register_initial_admin(client, progress)


if __name__ == "__main__":
    bootstrap_admin()
