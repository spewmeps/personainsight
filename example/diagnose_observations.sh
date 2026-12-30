#!/usr/bin/env bash
# Read-only diagnostics. Use the same interpreter preference as scripts/run_example.sh.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [[ -n ${PYTHON:-} ]]; then py=$PYTHON
elif [[ -x .venv/bin/python ]]; then py=.venv/bin/python
elif [[ -n ${VIRTUAL_ENV:-} ]]; then py="$VIRTUAL_ENV/bin/python"
elif [[ -n ${CONDA_PREFIX:-} && ${CONDA_DEFAULT_ENV:-} != base ]]; then py="$CONDA_PREFIX/bin/python"
else py=$(command -v python || command -v python3) || { echo "请设置 PYTHON 为项目 Python 路径" >&2; exit 2; }
fi
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
source scripts/database/gaussdb/env.sh "$py"
exec "$py" -B - "$@" <<'PY'
import argparse
import getpass
import os
import subprocess
import sys
import time
from pathlib import Path

parser = argparse.ArgumentParser(
    prog="bash example/diagnose_observations.sh",
    description="只读检查观察方向。退出码 0 表示一致，1 表示有差异，2 表示检查不完整。")
parser.add_argument("--user", default="100001", help="页面对应的用户 UID，默认 100001")
mode = parser.add_mutually_exclusive_group()
mode.add_argument("--offline", action="store_true", help="只检查本机，不请求服务")
mode.add_argument("--login", action="store_true", help="隐藏输入管理员会话令牌，核对本机 API 和前端代理")
args = parser.parse_args()
root = Path.cwd()
config = root / "config/memory/observations.yaml"
print("项目目录", root, "\nPython", sys.executable)
try:
    print("Git 提交", subprocess.check_output(
        ["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL, text=True).strip())
except (OSError, subprocess.CalledProcessError):
    print("未获取到 Git 版本")

try:
    import yaml
    raw = yaml.safe_load(config.read_text(encoding="utf-8"))
    rows = [r for r in raw["observations"] if r.get("enabled", True)]
    disk = [(g["name"], [r["name"] for r in rows if r["group"] == key])
            for key, g in raw["groups"].items()]
except Exception as exc:
    print(f"无法解析 {config} ({type(exc).__name__})，请检查 PyYAML 和配置")
    sys.exit(2)

def summarize(groups):
    return f"{len(groups)} 组 {sum(len(names) for _, names in groups)} 个观察方向"

def groups(data):
    return [(g["name"], list(g["directions"])) for g in data["groups"]]

print("磁盘配置", summarize(disk))
for name, names in disk:
    print(f"  {name}（{len(names)}）", "、".join(names))
try:
    from personainsight.core.config import ROOT
    from personainsight.core.resources import API_PORT, DASHBOARD_PORT, SERVER_URL
    from personainsight.engine.observations import catalog
    loaded = groups(catalog())
except Exception as exc:
    print(f"当前 Python 加载项目失败 ({type(exc).__name__})，请检查项目依赖、PERSONA_ROOT 和配置")
    sys.exit(2)
print("新进程加载", summarize(loaded), ROOT / "config/memory/observations.yaml")
issues = []
if len(disk) != 4 or len(rows) != 8:
    issues.append("磁盘配置与目标 4 组 8 方向不符，检查当前分支及部署的配置文件。")
if ROOT.resolve() != root or loaded != disk:
    issues.append("加载目录或方向与当前项目不一致，检查 PERSONA_ROOT、Python 环境及挂载目录。")

runtime = root / ".runtime"
for service, filename, marker in [
    ("API", "mem0.pid", b"example.api"),
    ("Worker", "worker.pid", b"personainsight"),
    ("前端", f"frontend-{DASHBOARD_PORT}.pid", b""),
]:
    try:
        pid = int((runtime / filename).read_text().strip())
        proc = Path("/proc") / str(pid)
        if pid <= 0 or marker not in (proc / "cmdline").read_bytes():
            raise ValueError
        cwd = (proc / "cwd").readlink()
        ticks = int((proc / "stat").read_text().rsplit(")", 1)[1].split()[19])
        started = time.time() - float(Path("/proc/uptime").read_text().split()[0]) + ticks / os.sysconf("SC_CLK_TCK")
        print(service, f"PID={pid}", cwd, "启动于", time.strftime("%F %T", time.localtime(started)))
        if marker and started < config.stat().st_mtime:
            print("  提示：进程早于配置文件修改时间，可能仍加载旧配置。")
    except (OSError, ValueError, IndexError):
        print(service, "未确认本项目托管的进程，容器或其他服务管理器需单独检查")

incomplete = False
if not args.offline:
    import httpx
    api = f"http://127.0.0.1:{API_PORT}"
    proxy = f"http://127.0.0.1:{DASHBOARD_PORT}/mem0-api"
    print("本机 API", api, "\n前端代理", proxy, flush=True)
    if SERVER_URL != api:
        print("提示：MEM0_SERVER_URL 与前端默认目标不同，请核对后端地址。本脚本只访问本机。")
    headers = {}
    if args.login:
        try:
            with open("/dev/tty", "w") as tty:
                token = getpass.getpass("确认以上本机服务可信后输入管理员 Bearer 令牌（不含 Bearer 前缀）：", stream=tty).strip()
        except (OSError, EOFError):
            print("请在交互式终端运行 --login")
            sys.exit(2)
        if not token or not token.isascii() or not token.isprintable() or " " in token:
            parser.error("令牌格式不正确")
        headers["Authorization"] = "Bearer " + token
    live = {}
    with httpx.Client(trust_env=False, timeout=5, follow_redirects=False) as client:
        for name, url in [("API", api), ("前端代理", proxy)]:
            try:
                response = client.get(url + "/site/sources", headers=headers,
                                      params={"user": args.user, "dataset": "extended", "limit": 1})
                if response.status_code in (401, 403):
                    print(name, response.status_code, "需要有效管理员会话，请使用 --login")
                elif response.status_code != 200:
                    print(name, "HTTP", response.status_code, "请检查用户、端口和服务状态")
                else:
                    observed = groups(response.json())
                    live[name] = observed
                    print(name, summarize(observed))
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                print(name, "无法获取方向列表", type(exc).__name__)
    incomplete = len(live) != 2
    if "API" in live and live["API"] != loaded:
        issues.append("运行中的 API 与新进程配置不一致，检查旧进程、服务目录或容器镜像。")
    if "前端代理" in live and live["前端代理"] != live.get("API", loaded):
        issues.append("前端代理返回的方向不同，检查 API_INTERNAL_URL、代理端口和后端实例。")
for issue in issues:
    print("差异：", issue)
if incomplete:
    print("在线检查不完整。也可在浏览器网络面板查看 /site/sources 完整响应的 groups，跳过 status_only=true。")
elif not issues:
    print("本地配置一致，未检查在线服务。" if args.offline else "配置、API 和前端代理一致。若页面仍不同，请核对浏览器访问的环境并强制刷新。")
sys.exit(1 if issues else 2 if incomplete else 0)
PY
