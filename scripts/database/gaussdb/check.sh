#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mode=${1:-}
case "$mode" in Centralized|Distributed) ;; *) echo "用法: bash check.sh Centralized|Distributed [--load-only]"; exit 2;; esac
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
(cd "$here"; sha256sum -c SHA256SUMS >/dev/null)
tar -xzf "$here/$mode.tar.gz" -C "$tmp" --no-same-owner
python -m zipfile -e "$here/gaussdb-1.0.4-py3-none-any.whl" "$tmp/adapter"
LD_LIBRARY_PATH="$tmp/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" python -I - "$tmp" "${2:-}" <<'PY'
import sys,os,ctypes
from pathlib import Path
root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root/'adapter'))
# Conda can resolve unversioned libssl.so to its own OpenSSL via RPATH.
# Load the vendor libraries in dependency order with process-local handles.
vendor_libs = [
    ctypes.CDLL(str(root / 'lib' / name), mode=ctypes.RTLD_LOCAL)
    for name in ('libcrypto.so', 'libssl.so', 'libpq.so.5')
]
import gaussdb
if not any(str(root/'lib/libpq.so.') in line for line in Path('/proc/self/maps').read_text().splitlines()):
    sys.exit('未加载包内 GaussDB libpq，已停止。')
print('Python',sys.version.split()[0],'gaussdb',gaussdb.__version__,'华为 libpq 加载成功')
if sys.argv[2]=='--load-only': sys.exit(0)
if sys.argv[2]: sys.exit('仅支持 --load-only 或省略该选项')
from dotenv import dotenv_values
config=dotenv_values(Path.cwd()/'.env')
dsn=os.getenv('MEM0_DB_DSN', config.get('MEM0_DB_DSN'))
timeout=int(os.getenv('MEM0_DB_TIMEOUT', config.get('MEM0_DB_TIMEOUT', '5')))
if not dsn: sys.exit('未找到 MEM0_DB_DSN，请在项目根目录运行。')
try:
    with gaussdb.connect(dsn,connect_timeout=timeout,autocommit=True) as db:
        with db.cursor() as cur:
            cur.execute('SELECT 1')
            if cur.fetchone()!=(1,):sys.exit('查询结果异常')
            print('数据库认证和 SELECT 1 均成功')
except Exception as exc:
    print('连接或查询失败',type(exc).__name__,'SQLSTATE',getattr(exc,'sqlstate',None) or '未知')
    sys.exit(1)
PY
