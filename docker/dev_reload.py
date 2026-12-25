"""Reload the entire backend after edits so HTTP and workers use the same code."""

import os
import signal
import subprocess
import sys
from pathlib import Path
from threading import Event

SOURCE = Path("/app/personainsight-api/src")


def snapshot():
    files = {}
    for path in SOURCE.rglob("*.py"):
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue  # An editor replaced the file during the scan.
        files[path] = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
    return files


def main():
    command = [sys.executable, "-m", "personainsight"]
    if os.getenv("PERSONA_DEV_RELOAD", "1").lower() in ("0", "false"):
        os.execv(sys.executable, command)

    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    while not stop.is_set():
        previous = snapshot()
        child = subprocess.Popen(command)
        try:
            while not stop.wait(0.75):
                current = snapshot()
                if current != previous:
                    print("Python 源码变更，等待后端进程退出后重新加载", flush=True)
                    break
                if child.poll() is not None:
                    return child.returncode
        finally:
            if child.poll() is None:
                child.terminate()
            child.wait()


if __name__ == "__main__":
    sys.exit(main())
