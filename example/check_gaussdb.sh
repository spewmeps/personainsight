#!/usr/bin/env bash
# Standalone diagnostics for the Python environment used by scripts/run_example.sh.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
usage() {
  cat <<'HELP'
用法：bash example/check_gaussdb.sh [--load-only|--connect|--fix]
  默认或 --load-only  检查解释器、配置、驱动和 libpq，不连接数据库
  --connect           额外使用应用连接检查认证、Schema 和 SELECT 1
  --fix               用本地离线包修复驱动，备份并更新 .env，然后执行 --connect
仅 --fix 会修改环境。可设置 PYTHON=/绝对路径/python。不会建表或启动服务。
退出码：0 通过，1 本地检查失败，2 参数错误，3 连接或查询失败。
HELP
}
if (( $# > 1 )); then usage >&2; exit 2; fi
case ${1:-} in
  -h|--help) usage; exit 0 ;;
  ''|--load-only|--connect|--fix) ;;
  *) usage >&2; exit 2 ;;
esac

# Keep this order aligned with scripts/run_example.sh. Never resolve venv symlinks.
echo "== 1. Python 环境（项目根目录 $PWD） =="
python_bin=''
inspect_python() {
  local label=$1 bin=$2
  if [[ -z $python_bin ]]; then
    python_bin=$bin
    label="$label，启动脚本选用"
  fi
  printf '[%s] %s ' "$label" "$bin"
  if ! "$bin" -c '
import importlib.util, sys
spec = importlib.util.find_spec("gaussdb")
print("Python", sys.version.split()[0], "| gaussdb:", spec.origin if spec else "未找到")
' 2>/dev/null; then
    echo "无法执行或检测失败"
  fi
}
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
if [[ -n ${PYTHON:-} ]]; then inspect_python PYTHON "$PYTHON"; fi
if [[ -x .venv/bin/python ]]; then inspect_python .venv .venv/bin/python; fi
if [[ -n ${VIRTUAL_ENV:-} ]]; then inspect_python VIRTUAL_ENV "$VIRTUAL_ENV/bin/python"; fi
if [[ -n ${CONDA_PREFIX:-} && ${CONDA_DEFAULT_ENV:-} != base ]]; then
  inspect_python Conda "$CONDA_PREFIX/bin/python"
fi
if path_python=$(command -v python || command -v python3); then
  inspect_python PATH "$path_python"
fi
if [[ -z $python_bin ]] || ! "$python_bin" -V >/dev/null 2>&1; then
  echo "[失败] 启动解释器不可用，请检查 PYTHON 或虚拟环境路径。"
  exit 1
fi

ulimit -c 0
if [[ ${1:-} == --fix ]]; then
  "$python_bin" -u scripts/database/gaussdb/repair.py
  set -- --connect
fi

echo "== 2. 有效配置与驱动文件 =="
"$python_bin" - <<'PY'
import os
import sys
from pathlib import Path

print("实际解释器:", sys.executable)
if sys.version_info[:2] not in ((3, 12), (3, 13)):
    print("[提示] 请核对项目要求的 Python 版本，建议使用 3.12 或 3.13。")
source = Path("personainsight-api/src/personainsight/repositories/db_driver.py")
code = source.read_text() if source.is_file() else ""
direct = "import gaussdb" in code and "MEM0_GAUSSDB_DRIVER_DIR" not in code
print("驱动加载方式:", "直接导入 Python 包" if direct else "请核对本机版本的 db_driver.py")
inherited = set(os.environ)
try:
    from personainsight.core.config import ROOT
except Exception as exc:
    print("[失败] 无法加载项目配置，请检查基础依赖和 Python 版本。",
          type(exc).__name__, getattr(exc, "name", "") or "")
    sys.exit(1)

print("配置文件:", ROOT / ".env", "存在" if (ROOT / ".env").is_file() else "不存在")
env = os.environ
driver = env.get("MEM0_DB_DRIVER", "psycopg2").strip().lower()
print("MEM0_DB_DRIVER:", driver if driver in ("psycopg2", "gaussdb") else "无效")
for key in ("MEM0_DB_DSN", "MEM0_DB_SCHEMA", "MEM0_GAUSSDB_LIB_DIR",
            "MEM0_GAUSSDB_MODE", "MEM0_GAUSSDB_DRIVER_DIR"):
    print(key, "已设置" if env.get(key) else "未设置",
          "（进程环境优先）" if key in inherited else "")
if direct and (env.get("MEM0_GAUSSDB_MODE") or env.get("MEM0_GAUSSDB_DRIVER_DIR")):
    print("[提示] MODE 和 DRIVER_DIR 仅用于 --fix 选择离线包，应用启动时读取 LIB_DIR。")
old = ROOT / (env.get("MEM0_GAUSSDB_DRIVER_DIR") or ".runtime/gaussdb-check")
if old.is_dir():
    for path in sorted(old.glob("*.tar*")):
        print("发现归档:", path.name)
elif env.get("MEM0_GAUSSDB_DRIVER_DIR"):
    print("[提示] 旧驱动目录不存在。")
if driver != "gaussdb":
    sys.exit("[失败] 当前应用未选择 gaussdb。请核对 .env 和进程环境中的 MEM0_DB_DRIVER。")
if not env.get("MEM0_DB_DSN"):
    print("[提示] 本地加载无需 DSN，连接检查需要 MEM0_DB_DSN。")
if env.get("MEM0_GAUSSDB_LIB_DIR"):
    lib = ROOT / env["MEM0_GAUSSDB_LIB_DIR"] / "libpq.so.5"
    print("指定客户端库:", lib)
    if not lib.is_file():
        sys.exit("[失败] MEM0_GAUSSDB_LIB_DIR 应直接包含 libpq.so.5。")
PY

echo "== 3. 应用驱动与动态库 =="
if [[ -f scripts/database/gaussdb/env.sh ]]; then
  # The loader needs LD_LIBRARY_PATH before the next Python process starts.
  source scripts/database/gaussdb/env.sh "$python_bin"
else
  echo "[提示] 本机缺少新版 env.sh，使用当前动态库搜索路径。"
fi
# Native client failures bypass Python exception handling. Preserve stage output
# and avoid writing a core file containing database credentials.
rc=0
run_driver_check() { "$python_bin" -u - "$@"; }
run_driver_check "${1:-}" "${gauss_lib_dir:-}" <<'PY' || rc=$?
import os
import re
import shlex
import sys
from contextlib import closing
from pathlib import Path

try:
    from personainsight.repositories import db_driver
    db = db_driver.driver()
    print("gaussdb:", db.__version__, db.__file__)
    print("libpq 版本:", db.pq.version())
except Exception as exc:
    cause = exc.__cause__ or exc
    if "libpq library not found" in str(exc):
        print("[失败] Python 找不到 libpq。已有项目离线包时可运行 bash example/check_gaussdb.sh --fix")
    elif isinstance(cause, ModuleNotFoundError):
        print("[失败] 缺少模块:", cause.name)
        if cause.name == "gaussdb":
            py = shlex.quote(sys.executable)
            print("安装到启动环境，以下命令任选一条：")
            print(f"  {py} -m pip install gaussdb==1.0.4")
            print(f"  uv pip install --python {py} gaussdb==1.0.4")
            print('若其他环境已安装，可用 PYTHON="/路径/bin/python" bash example/check_gaussdb.sh 复查。')
    else:
        print("[失败] 驱动加载异常:", type(cause).__name__)
        print("请检查 gaussdb 版本、libpq.so.5、OpenSSL 依赖和 LD_LIBRARY_PATH。")
        print("单独查看导入错误:", shlex.quote(sys.executable), "-c 'import gaussdb'")
    sys.exit(1)

maps = Path("/proc/self/maps")
if maps.is_file():
    paths = {line.split(maxsplit=5)[-1] for line in maps.read_text().splitlines()
             if "/libpq.so" in line}
    print("实际加载的 libpq:", sorted(paths) or "未发现独立的 libpq.so")
    if sys.argv[2] and not any(Path(p).parent == Path(sys.argv[2]) for p in paths):
        sys.exit("[失败] 未加载指定目录中的 libpq，请检查软链接和动态库搜索路径。")
else:
    print("[提示] 无法通过 /proc/self/maps 核实动态库路径。")
if sys.argv[1] != "--connect":
    print("[通过] 本地驱动已加载。加 --connect 可验证数据库连接。")
    sys.exit(0)

print("== 4. 数据库连接、认证与应用 Schema ==")
if not os.getenv("MEM0_DB_DSN"):
    print("[失败] 缺少 MEM0_DB_DSN。")
    sys.exit(3)
stage = "驱动解析连接参数"
try:
    print("使用虚构参数验证客户端解析能力（尚未连接数据库）...")
    from gaussdb.conninfo import conninfo_to_dict
    conninfo_to_dict("host=127.0.0.1 port=5432 dbname=diag user=diag")
    print("参数解析通过，正在使用应用配置连接数据库...")
    stage = "应用依赖和配置"
    from personainsight.repositories.database import connect
    stage = "数据库连接或认证"
    with closing(connect()) as conn, conn.cursor() as cur:
        stage = "SELECT 1"
        cur.execute("SELECT 1")
        if cur.fetchone()[0] != 1:
            raise RuntimeError("unexpected result")
except Exception as exc:
    # Never print raw connection exceptions, which may contain credentials.
    state = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None) or ""
    state = state if re.fullmatch("[A-Z0-9]{5}", state) else "未知"
    message = str(exc).lower()
    if "mem0_db_schema" in message or state in ("3F000", "42501"):
        stage = "应用 Schema 不存在或权限不足，请检查 MEM0_DB_SCHEMA 和 USAGE 权限"
    elif state.startswith("28") or "authentication failed" in message:
        stage = "认证失败，请核对账号、密码和服务端认证策略"
    elif any(s in message for s in ("timeout", "timed out", "refused", "translate host", "unreachable")):
        stage = "网络连接失败，请核对主机、端口、DNS 和防火墙"
    elif "ssl" in message or "certificate" in message:
        stage = "TLS 连接失败，请核对证书和 sslmode"
    print(f"[失败] {stage}（{type(exc).__name__}，SQLSTATE={state}）")
    sys.exit(3)
print("[通过] 驱动、连接、认证、应用 Schema 和 SELECT 1 均正常。")
PY
if (( rc == 139 || rc == 134 )); then
  echo "[失败] 客户端进程异常终止（退出码 $rc）。请根据上方最后一步核对 gaussdb 与实际加载的 libpq 是否兼容。"
  echo "如需指定配套客户端库，请将 MEM0_GAUSSDB_LIB_DIR 指向直接包含 libpq.so.5 的可信目录。"
  exit 1
fi
exit "$rc"
