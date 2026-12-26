"""Linux process management for the local profile scheduler."""

import argparse
import fcntl
import os
import signal
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep

ROOT = Path.cwd()
STATE = ROOT / ".runtime"
PID = STATE / "worker.pid"
LOG = STATE / "worker.log"
READY = STATE / "worker.ready"
MODULE = "personainsight.workers.scheduler"


def running(pid):
    proc = Path("/proc") / str(pid)
    try:
        args = (proc / "cmdline").read_bytes().split(b"\0")
        return (proc / "cwd").resolve() == ROOT and any(
            args[i : i + 2] == [b"-m", MODULE.encode()] for i in range(len(args))
        )
    except (OSError, RuntimeError):
        return False


def current():
    if not PID.exists():
        return None
    raw = PID.read_text().strip()
    if not raw.isdecimal() or int(raw) <= 1 or int(raw) > 2**31 - 1:
        raise SystemExit("worker.pid 内容无效，请检查后重试")
    pid = int(raw)
    if running(pid):
        return pid
    if Path(f"/proc/{pid}/cwd").exists():
        raise SystemExit("PID 对应其他进程，拒绝操作，请检查 .runtime/worker.pid")
    PID.unlink(missing_ok=True)
    READY.unlink(missing_ok=True)
    return None


def stop(pid):
    if not pid:
        print("本地 Worker 未运行")
        return
    print(f"等待 Worker PID={pid} 完成在途任务", flush=True)
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    deadline = monotonic() + 600
    while running(pid):
        if monotonic() > deadline:
            raise SystemExit("Worker 仍在退出，保留 PID，不强制终止")
        sleep(0.25)
    PID.unlink(missing_ok=True)
    READY.unlink(missing_ok=True)
    print("Worker 已停止")


def start(args, lock):
    READY.unlink(missing_ok=True)
    cmd = [sys.executable, "-u", "-m", MODULE, "--standalone"]
    if args.debug:
        cmd.append("--debug")
    if args.once:
        cmd.append("--once")
    if args.foreground or args.once:
        PID.write_text(f"{os.getpid()}\n")
        # The lock descriptor is close-on-exec.
        os.execv(sys.executable, cmd)
    from personainsight.core.config import number

    timeout = number("MEM0_START_TIMEOUT", 300)
    with LOG.open("ab") as log:
        offset = log.tell()
        child = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    PID.write_text(f"{child.pid}\n")
    fcntl.flock(lock, fcntl.LOCK_UN)
    print(f"后台启动 Worker PID={child.pid}，日志 .runtime/worker.log", flush=True)
    deadline = monotonic() + timeout
    with LOG.open(encoding="utf-8", errors="replace") as reader:
        reader.seek(offset)
        while True:
            code = child.poll()
            if args.debug or code is not None:
                print(reader.read(), end="", flush=True)
            if code is not None:
                raise SystemExit(
                    f"Worker 已退出，退出码 {code}，请检查 .runtime/worker.log"
                )
            if READY.exists() and READY.read_text().startswith(f"{child.pid} "):
                print(f"Worker 已就绪，PID={child.pid}，脚本退出后继续运行")
                return
            if monotonic() >= deadline:
                raise SystemExit(
                    "等待就绪超时，进程仍在启动，请用 --status 和 --logs 检查"
                )
            sleep(0.25)


def main():
    parser = argparse.ArgumentParser(
        prog="bash start_worker.sh", description="默认在后台启动画像调度器和执行器"
    )
    group = parser.add_mutually_exclusive_group()
    for name, help_text in [
        ("foreground", "前台运行"),
        ("status", "查看运行状态"),
        ("logs", "持续查看后台日志"),
        ("stop", "停止"),
        ("restart", "重启"),
        ("once", "前台同步一次全部待处理 Spark 用户"),
    ]:
        group.add_argument("--" + name, action="store_true", help=help_text)
    parser.add_argument("--debug", action="store_true", help="显示启动和同步诊断")
    args = parser.parse_args()
    STATE.mkdir(mode=0o700, exist_ok=True)
    if args.logs:
        if not LOG.exists():
            raise SystemExit("暂无后台日志")
        os.execlp("tail", "tail", "-n", "100", "-F", str(LOG))
    with (STATE / "start.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pid = current()
        if args.status:
            if not pid:
                print("本地 Worker 未运行")
                return 3
            marker = READY.read_text() if READY.exists() else ""
            print(
                f"Worker PID={pid} "
                + (
                    marker.split(" ", 1)[1]
                    if marker.startswith(f"{pid} ")
                    else "进程存在，尚未确认就绪"
                )
            )
            return 0
        if args.stop or args.restart:
            stop(pid)
            if args.stop:
                return 0
        elif pid:
            if args.once:
                fcntl.flock(lock, fcntl.LOCK_UN)
                from personainsight.cli import worker_service

                return worker_service.main(local_pid=pid)
            if args.foreground:
                raise SystemExit(f"已有 Worker PID={pid}，请先停止，避免重复执行")
            print(f"Worker 进程已存在，PID={pid}，请用 --status 查看")
            return 0
        start(args, lock)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
