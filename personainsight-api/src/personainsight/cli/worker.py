"""Linux process management for the local profile scheduler."""

import argparse
import fcntl
import os
import signal
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep, time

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


def tenant_status(*, quiet=False):
    """Observe the same two-int lock as dispatch without contending for it."""
    from personainsight.repositories.database import transaction
    from personainsight.workers.diagnostics import diagnostic

    tenant = os.getenv("MEM0_TENANT", "demo")
    try:
        with transaction() as cur:
            cur.execute(
                """SELECT current_database(), current_schema(), (
                    SELECT pid FROM pg_locks
                    WHERE locktype='advisory' AND granted AND objsubid=2
                    AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
                    AND classid=2014 AND objid=hashtext(%s)::oid
                    LIMIT 1)""",
                (tenant,),
            )
            database, schema, owner = cur.fetchone()
    except Exception as exc:  # noqa: BLE001 - status must not leak connection details
        if not quiet:
            print(diagnostic(exc, f"租户={tenant} 调度锁状态未知"))
        return None
    if not quiet:
        print(f"数据库={database} 模式={schema} 租户={tenant}")
    if owner is None:
        if not quiet:
            print("当前没有会话持有租户调度锁")
        return False
    if quiet:
        return True
    print(f"租户调度锁已占用，数据库会话 PID={owner}（非本地进程号）")
    try:
        with transaction() as cur:
            cur.execute(
                """SELECT state, to_timestamp(started_at),
                          extract(epoch FROM now()) - started_at
                   FROM spark_persona_core_schedule_execution
                   WHERE tenant_id=%s AND source_kind='forecast'
                   ORDER BY started_at DESC LIMIT 1""",
                (tenant,),
            )
            recent = cur.fetchone()
            from personainsight.workers import backlog

            print(
                "当前同步进度 "
                + backlog.queue_message(backlog.queue_summary(cur, tenant, time()))
            )
        if recent:
            state, started, age = recent
            print(
                f"最近一次每分钟调度检查：{started}，状态={state}，距今 {int(age)} 秒"
            )
        else:
            print("当前模式没有该租户的每分钟调度检查记录")
    except Exception as exc:  # noqa: BLE001 - history is optional for legacy workers
        print(diagnostic(exc, "无法读取调度检查记录"))
    return True


def status(pid):
    if pid:
        marker = READY.read_text() if READY.exists() else ""
        print(
            f"本地 Worker PID={pid} "
            + (
                marker.split(" ", 1)[1]
                if marker.startswith(f"{pid} ")
                else "进程存在，尚未确认就绪"
            )
        )
    else:
        print("本地脚本未管理运行中的 Worker")
    held = tenant_status()
    if held and not pid:
        print(
            "其他实例持有调度锁，请检查后端容器或其他主机。--stop 仅停止本地脚本管理的进程。"
        )
        print("查看容器日志：bash compose.sh logs --tail 100 backend")
    if held is None:
        return 1
    return 0 if held else 3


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
    if args.foreground:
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
    if args.once:
        from personainsight.cli import worker_service

        return worker_service.main()
    STATE.mkdir(mode=0o700, exist_ok=True)
    if args.logs:
        if not LOG.exists():
            raise SystemExit("暂无后台日志")
        os.execlp("tail", "tail", "-n", "100", "-F", str(LOG))
    with (STATE / "start.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pid = current()
        if args.status:
            return status(pid)
        if args.stop or args.restart:
            stop(pid)
            if args.stop:
                return 0
        elif pid:
            if args.foreground:
                raise SystemExit(f"已有 Worker PID={pid}，请先停止，避免重复执行")
            print(f"Worker 进程已存在，PID={pid}，请用 --status 查看")
            return 0
        if not args.foreground and tenant_status(quiet=True):
            print(
                "该租户已有调度器，跳过本地启动。请用 bash start_worker.sh --status 查看详情。"
            )
            return 1
        start(args, lock)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
