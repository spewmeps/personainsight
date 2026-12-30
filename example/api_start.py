"""Check the demo API before seeding, sharing lifecycle files with run_stack.sh."""

import errno
import fcntl
import hashlib
import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from personainsight.core.config import ROOT, number
from personainsight.core.credentials import RUNTIME
from personainsight.core.resources import API_HOST, API_PORT, SERVER_URL


def _probe(client):
    for path, expected in (("/health", "ok"), ("/ready", "ready")):
        try:
            response = client.get(path)
        except httpx.ConnectTimeout as exc:
            # Some hosts silently drop connections to unused loopback ports.
            if path == "/health" and SERVER_URL == f"http://127.0.0.1:{API_PORT}":
                with socket.socket() as probe:
                    try:
                        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        probe.bind(("127.0.0.1", API_PORT))
                    except OSError:
                        pass
                    else:
                        return "未监听"
            raise RuntimeError(f"连接 {SERVER_URL}{path} 超时") from exc
        except httpx.ConnectError as exc:
            cause = exc
            while cause:
                if isinstance(cause, OSError) and cause.errno == errno.ECONNREFUSED:
                    return "未监听"
                cause = cause.__cause__ or cause.__context__
            raise RuntimeError(
                f"无法连接 {SERVER_URL}{path}，请检查服务地址和网络"
            ) from exc
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"请求 {SERVER_URL}{path} 失败，请检查端口和服务状态"
            ) from exc
        if path == "/ready" and response.status_code == 503:
            return "等待就绪"
        try:
            data = response.json()
        except ValueError:
            data = None
        if (
            response.status_code != 200
            or not isinstance(data, dict)
            or data.get("status") != expected
        ):
            raise RuntimeError(
                f"{SERVER_URL}{path} 返回异常（HTTP {response.status_code}），请核对端口和服务类型"
            )
    return "就绪"


@contextmanager
def _startup_lock(deadline):
    RUNTIME.mkdir(mode=0o711, exist_ok=True)
    with (RUNTIME / "start.lock").open("a") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise RuntimeError("等待本地 API 启动锁超时") from None
                time.sleep(0.25)
        yield


def _signature():
    """Hash the actual checkout, including uncommitted edits and removed files."""
    digest = hashlib.sha256()
    for directory, pattern in (
        ("personainsight-api/src/personainsight", "*.py"),
        ("example", "*.py"),
        ("config", "*.yaml"),
        ("db/core", "*.sql"),
        ("db/console", "*.sql"),
    ):
        for path in sorted((ROOT / directory).rglob(pattern)):
            digest.update(str(path.relative_to(ROOT)).encode() + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _managed_signature():
    """None means unmanaged. Empty means a managed API predating version stamps."""
    try:
        pid = int((RUNTIME / "mem0.pid").read_text().strip())
        proc = Path("/proc") / str(pid)
        if pid <= 1 or (proc / "cwd").resolve() != ROOT:
            return None
        args = (proc / "cmdline").read_bytes().split(b"\0")
        if args[1:] != [b"-m", b"example.api", b""]:
            return None
        env = dict(
            pair.split(b"=", 1)
            for pair in (proc / "environ").read_bytes().split(b"\0")
            if b"=" in pair
        )
        if env.get(b"MEM0_API_PORT", b"28888") != str(API_PORT).encode():
            return None
        return env.get(b"PERSONA_API_SIGNATURE", b"").decode("ascii")
    except (OSError, ValueError):
        return None


def _report_version(progress):
    from personainsight.cli.worker import running
    from personainsight.engine.observations import catalog
    from personainsight.models.registry import CONFIG_VERSION

    try:
        rev = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        rev = "未知"
    groups = catalog()["groups"]
    count = sum(len(g["directions"]) for g in groups)
    expected = _signature()
    actual = _managed_signature() if _local_api() else None
    status = (
        "非本项目托管或未运行"
        if actual is None
        else (actual[:12] or "旧进程无版本标识")
    )
    progress(
        f"本地 Git={rev} 配置={CONFIG_VERSION[:12]} {len(groups)} 组 {count} 个观察方向"
    )
    progress(f"本地版本={expected[:12]} 运行中 API={status}")
    try:
        pid = int((RUNTIME / "worker.pid").read_text())
        managed = pid > 1 and running(pid)
    except (OSError, ValueError):
        managed = False
    progress(
        f"Worker PID={pid}，配置变化后请单独重启"
        if managed
        else "未检测到本项目托管的 Worker"
    )
    return expected, actual


def check_api(progress):
    expected, actual = _report_version(progress)
    with httpx.Client(base_url=SERVER_URL, timeout=3, trust_env=False) as client:
        state = _probe(client)
    progress(f"API {SERVER_URL} {state}")
    if actual is not None and actual != expected:
        progress("API 版本不匹配，请执行 bash start_frontend.sh --with-api")
    return state == "就绪" and actual == expected


def _start():
    pid_file = RUNTIME / "mem0.pid"
    if pid_file.exists():
        pid = pid_file.read_text().strip()
        if pid.isdecimal() and (Path("/proc") / pid / "cmdline").is_file():
            args = (Path("/proc") / pid / "cmdline").read_bytes().split(b"\0")
            if b"example.api" in args:
                raise RuntimeError(
                    f"本地 API 进程 PID={pid} 仍在运行，请核对端口和 .runtime/mem0.log"
                )
    log = RUNTIME / "mem0.log"
    with open(
        log, "ab", opener=lambda path, flags: os.open(path, flags, 0o600)
    ) as stream:
        child = subprocess.Popen(
            [sys.executable, "-m", "example.api"],
            cwd=ROOT,
            env={**os.environ, "PERSONA_API_SIGNATURE": _signature()},
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    pid_file.write_text(f"{child.pid}\n")
    return child


def _relay(offset, progress):
    log = RUNTIME / "mem0.log"
    if not log.exists():
        return offset
    with log.open("rb") as stream:
        stream.seek(offset)
        while line := stream.readline():
            if not line.endswith(b"\n"):
                break
            if line.startswith(b"[demo-api] "):
                progress(line.decode(errors="replace").strip())
            offset = stream.tell()
    return offset


def _stop_local_api(progress, deadline):
    pid_file = RUNTIME / "mem0.pid"
    if not pid_file.exists():
        return
    value = pid_file.read_text().strip()
    if not value.isdecimal() or not 1 < int(value) <= 2**31 - 1:
        raise RuntimeError("无效的 .runtime/mem0.pid，拒绝重启")
    pid = int(value)
    proc = Path("/proc") / value
    try:
        args = (proc / "cmdline").read_bytes().split(b"\0")
        if args != [b""]:
            if (proc / "cwd").resolve() != ROOT or args[1:] != [
                b"-m",
                b"example.api",
                b"",
            ]:
                raise RuntimeError(f"PID={pid} 不属于本项目的本地 API，拒绝重启")
            env = (proc / "environ").read_bytes().split(b"\0")
            port = next(
                (v.partition(b"=")[2] for v in env if v.startswith(b"MEM0_API_PORT=")),
                b"28888",
            )
            if port != str(API_PORT).encode():
                raise RuntimeError(f"PID={pid} 使用其他端口，请核对 MEM0_API_PORT")
            progress(f"正在停止本地 API，PID={pid}")
            os.kill(pid, signal.SIGTERM)
            # cmdline can empty before the kernel releases listening sockets.
            # A zombie has closed its descriptors and only awaits its parent.
            while (proc / "stat").read_bytes().rsplit(b")", 1)[1].split()[0] != b"Z":
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"等待本地 API 停止超时，PID={pid}")
                time.sleep(0.1)
    except (FileNotFoundError, ProcessLookupError):
        pass
    pid_file.unlink(missing_ok=True)


def _local_api():
    url = urlsplit(SERVER_URL)
    return (
        url.scheme == "http"
        and url.hostname in ("localhost", "127.0.0.1")
        and (url.port or 80) == API_PORT
        and API_HOST == "127.0.0.1"
    )


def stop_api(progress):
    if not _local_api():
        raise RuntimeError("仅支持停止本机 Demo API")
    deadline = time.monotonic() + number("MEM0_START_TIMEOUT", 300)
    with _startup_lock(deadline):
        _stop_local_api(progress, deadline)
        with httpx.Client(base_url=SERVER_URL, timeout=3, trust_env=False) as client:
            if _probe(client) != "未监听":
                raise RuntimeError("API 端口仍被占用，请通过原启动方式停止服务")


def ensure_api(progress, *, debug=False, restart=False, refresh=False):
    local = _local_api()
    expected, actual = _report_version(progress) if refresh else (None, None)
    stale = actual is not None and actual != expected
    started = time.monotonic()
    timeout = number("MEM0_START_TIMEOUT", 300)
    deadline = started + timeout
    next_report = started + 5
    progress(f"检查 PersonaInsight API {SERVER_URL} 的 /health 和 /ready")
    with httpx.Client(base_url=SERVER_URL, timeout=3, trust_env=False) as client:
        if restart and not local:
            raise RuntimeError("仅支持重启本机 Demo API")
        state = None if restart or stale else _probe(client)
        if state == "就绪":
            progress("PersonaInsight API 已启动并就绪，复用现有服务")
            return
        if not local:
            raise RuntimeError(
                f"PersonaInsight API {SERVER_URL} {state}，请检查配置的后端服务，仅自动启动本机 Demo API"
            )
        with _startup_lock(deadline):
            if refresh and not restart:
                # Another starter may have replaced the old process while we waited.
                current = _managed_signature()
                if current is not None and current != expected:
                    progress("托管 API 版本已过期，重新加载代码和配置")
                    restart = True
            if restart:
                _stop_local_api(progress, deadline)
            state = _probe(client)
            if restart and state != "未监听":
                raise RuntimeError(
                    "端口已有非本脚本管理的服务，请通过原启动方式重启（如 Docker Compose）"
                )
            child = None
            if state == "未监听":
                progress(
                    "本地 PersonaInsight API 未启动，正在后台启动，日志见 .runtime/mem0.log"
                )
                log = RUNTIME / "mem0.log"
                offset = log.stat().st_size if log.exists() else 0
                child = _start()
                progress(f"PersonaInsight API PID={child.pid}，最长等待 {timeout} 秒")
            elif state == "等待就绪":
                progress("PersonaInsight API 已启动，等待 /ready 就绪")
            try:
                while state != "就绪":
                    exited = child is not None and child.poll() is not None
                    if child is not None and (debug or exited):
                        offset = _relay(offset, progress)
                    if exited:
                        raise RuntimeError(
                            f"PersonaInsight API 启动失败，退出码 {child.returncode}，请检查 .runtime/mem0.log"
                        )
                    now = time.monotonic()
                    if now >= next_report:
                        progress(
                            f"等待 PersonaInsight API，已用 {now - started:.0f} 秒，{SERVER_URL} {state}，日志 .runtime/mem0.log"
                        )
                        next_report = now + 5
                    if now >= deadline:
                        raise RuntimeError(
                            f"PersonaInsight API 就绪超时（{state}），请检查 {SERVER_URL}/ready 和 .runtime/mem0.log"
                        )
                    time.sleep(0.5)
                    state = _probe(client)
            except (Exception, KeyboardInterrupt):
                if child is not None:
                    if child.poll() is None:
                        child.terminate()
                        try:
                            child.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            child.kill()
                            child.wait()
                    (RUNTIME / "mem0.pid").unlink(missing_ok=True)
                raise
            if child is None:
                progress("PersonaInsight API 已启动并就绪，复用现有服务")
            else:
                if debug:
                    _relay(offset, progress)
                progress(
                    f"本地 PersonaInsight API 已自动启动并就绪，PID={child.pid}，日志见 .runtime/mem0.log"
                )
