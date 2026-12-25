"""One backend container. Supervise HTTP, elected scheduler and task executors."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from threading import Event

import httpx

from personainsight.core.config import configure, number
from personainsight.core.resources import API_URL, flag


def main():
    os.umask(0o077)
    configure()
    ready = Path("/tmp/persona.ready")
    ready.unlink(missing_ok=True)
    os.environ["BACKEND_READY_FILE"] = str(ready)
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    processes = []

    markers = []

    def start(*args):
        env = os.environ.copy()
        if "personainsight.workers.dispatch" in args:
            marker = Path(f"/tmp/persona-{len(processes)}.ready")
            marker.unlink(missing_ok=True)
            env["PERSONA_CHILD_READY"] = str(marker)
            markers.append(marker)
        processes.append(subprocess.Popen([sys.executable, *args], env=env))

    def check():
        for child in processes:
            if child.poll() is not None:
                raise SystemExit(f"后台进程退出 {child.args[1:]}，交由容器重启")

    try:
        start("-m", "personainsight.api.http_api")
        deadline = time.monotonic() + number("MEM0_START_TIMEOUT", 300)
        with httpx.Client(base_url=API_URL, trust_env=False, timeout=3) as client:
            while not stop.wait(0.5):
                check()
                if time.monotonic() > deadline:
                    raise SystemExit("API 启动超时")
                try:
                    if client.get("/health").is_success:
                        break
                except httpx.HTTPError:
                    continue
        if stop.is_set():
            return
        if flag("MEM0_BOOTSTRAP_ADMIN"):
            subprocess.run(
                [sys.executable, "-m", "personainsight.cli.bootstrap_admin"], check=True
            )
        if flag("MEM0_AUTO_WORKER"):
            if flag("MEM0_PROFILE_SCHEDULER", True):
                start("-m", "personainsight.workers.dispatch", "--role", "scheduler")
                for _ in range(number("MEM0_EXECUTORS", 1, 8)):
                    start("-m", "personainsight.workers.dispatch", "--role", "worker")
            else:
                start("-m", "personainsight.workers.scheduler")
        while not all(marker.exists() for marker in markers):
            check()
            if stop.wait(0.3):
                return
            if time.monotonic() > deadline:
                raise SystemExit("调度或执行进程启动超时")
        ready.touch()
        while not stop.wait(1):
            check()
    finally:
        ready.unlink(missing_ok=True)
        # Keep HTTP available until in-flight publication and acknowledgement finish.
        for group in (processes[1:], processes[:1]):
            for proc in group:
                if proc.poll() is None:
                    proc.terminate()
            for proc in group:
                proc.wait()


if __name__ == "__main__":
    main()
