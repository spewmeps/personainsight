#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
if (( $# > 1 )) || [[ -n ${1:-} && $1 != --load-only ]]; then
  echo "用法: bash scripts/database/gaussdb/check.sh [--load-only]" >&2
  exit 2
fi
python_bin=${PYTHON:-python}
if [[ -z ${PYTHON:-} && -x .venv/bin/python ]]; then python_bin=.venv/bin/python; fi
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
export MEM0_DB_DRIVER=gaussdb
source scripts/database/gaussdb/env.sh "$python_bin"
exec "$python_bin" - "${1:-}" "$gauss_lib_dir" <<'PY'
import os
import sys
from pathlib import Path
from personainsight.core.config import number
from personainsight.repositories.db_driver import driver, sqlstate

gaussdb = driver()
print("gaussdb", gaussdb.__version__, "libpq", gaussdb.pq.version())
maps = Path("/proc/self/maps")
if maps.is_file():
    paths = {line.split(maxsplit=5)[-1] for line in maps.read_text().splitlines()
             if "/libpq.so" in line}
    print("libpq 路径", sorted(paths))
    if sys.argv[2] and not any(Path(p).parent == Path(sys.argv[2]) for p in paths):
        sys.exit("未检测到指定目录的 libpq，请检查动态库搜索路径")
if sys.argv[1] == "--load-only":
    sys.exit(0)
dsn = os.getenv("MEM0_DB_DSN")
if not dsn:
    sys.exit("未找到 MEM0_DB_DSN")
try:
    with gaussdb.connect(dsn, connect_timeout=number("MEM0_DB_TIMEOUT", 5),
                         autocommit=True) as db, db.cursor() as cur:
        cur.execute("SELECT version()")
        print(cur.fetchone()[0])
except Exception as exc:
    print("连接或查询失败", type(exc).__name__, "SQLSTATE", sqlstate(exc) or "未知")
    sys.exit(1)
PY
