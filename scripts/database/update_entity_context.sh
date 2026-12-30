#!/usr/bin/env bash
# Upgrade only the Spark feed's entity_context column. Run as the table owner.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PERSONA_ROOT="$PWD"
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
python_bin="${PYTHON_BIN:-$PWD/.venv/bin/python}"
if [[ ! -x "$python_bin" ]]; then python_bin="${PYTHON_BIN:-python3}"; fi
source scripts/database/gaussdb/env.sh "$python_bin"
exec "$python_bin" - "$@" <<'PY'
import argparse
import sys
from contextlib import closing

from personainsight.core.config import ROOT
from personainsight.core.resources import SPARK_SCHEMA
from personainsight.repositories.database import _open_connection
from personainsight.repositories.db_driver import atomic

parser = argparse.ArgumentParser(description="将行为表 entity_context 从限长 varchar 扩容到 text")
parser.add_argument("--check", action="store_true", help="只检查当前字段类型")
args = parser.parse_args()
table = f'"{SPARK_SCHEMA}".spark_ai_assistant_user_portrait_feed'


def column(cur):
    cur.execute("""
        SELECT atttypid::regtype::text, atttypmod
        FROM pg_attribute WHERE attrelid = %s::regclass
          AND attname = 'entity_context' AND NOT attisdropped
    """, (table,))
    row = cur.fetchone()
    if not row:
        sys.exit("未找到 entity_context 字段，请核对 MEM0_SPARK_SCHEMA。")
    return row


def upgrade():
    with closing(_open_connection()) as conn, atomic(conn), conn.cursor() as cur:
        kind, modifier = column(cur)
        print(f"目标表 {table}，当前类型 {kind}" + (f"({modifier - 4})" if modifier > 0 else ""))
        if kind == "text" or (kind in ("character varying", "varchar") and modifier < 0):
            return "字段已不限长，无需更新。"
        if kind not in ("character varying", "varchar") or modifier <= 0:
            sys.exit("字段类型不符合预期，已停止。")
        if args.check:
            return "需要扩容，本次只检查，未修改。"
        sql = (ROOT / "db/external/migrate_entity_context.sql").read_text(encoding="utf-8")
        # The driver owns the transaction so the postcondition is verified before commit.
        body = sql.split("\nBEGIN;\n", 1)[1].rsplit("\nCOMMIT;", 1)[0]
        cur.execute("SET LOCAL statement_timeout = 60000")
        cur.execute(body.replace("spark.", f'"{SPARK_SCHEMA}".'))
        if column(cur)[0] != "text":
            raise RuntimeError("字段类型校验失败")
    return "更新成功，entity_context 已扩容为 text。"


try:
    print(upgrade())
except Exception as exc:
    code = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
    print(f"更新未完成（{code or type(exc).__name__}），请检查连接、表所有者权限及锁占用。", file=sys.stderr)
    sys.exit(1)
PY
