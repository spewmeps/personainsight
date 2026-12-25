"""Select the credential for this checkout's local Compose backend only."""

import json
import os
import subprocess

from personainsight.core import resources
from personainsight.core.credentials import RUNTIME


def _docker(*args):
    return subprocess.check_output(
        ["docker", *args], text=True, stderr=subprocess.DEVNULL, timeout=4
    ).strip()


def configure_backend():
    if os.getenv("MEM0_SERVER_KEY") or os.getenv("MEM0_DB_DSN"):
        return
    port = str(resources.API_PORT)
    if resources.SERVER_URL != f"http://127.0.0.1:{port}":
        return
    state = RUNTIME / "compose/state"
    key = state / "server.key"
    try:
        if not key.is_file():
            return
        containers = _docker(
            "ps",
            "-q",
            "--filter",
            "label=com.docker.compose.project=personainsight",
            "--filter",
            "label=com.docker.compose.service=backend",
        ).split()
        for container in containers:
            # Inspect only the state mount and port bindings, never container secrets.
            info = _docker(
                "inspect",
                "--format",
                '{{range .Mounts}}{{if eq .Destination "/app/.runtime"}}{{.Source}}{{end}}{{end}}'
                '\n{{json (index .NetworkSettings.Ports "8000/tcp")}}',
                container,
            )
            mount, _, bindings = info.partition("\n")
            if mount != str(state):
                continue
            if any(
                item["HostPort"] == port and item["HostIp"] in ("127.0.0.1", "0.0.0.0")
                for item in json.loads(bindings) or []
            ):
                value = key.read_text().strip()
                if not value:
                    raise ValueError(f"本机 Compose 服务密钥为空，请检查 {key}")
                # The stdio MCP child inherits the same credential as the CLI.
                os.environ["MEM0_SERVER_KEY"] = value
                return
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        # Docker is optional for standalone examples.
        return
