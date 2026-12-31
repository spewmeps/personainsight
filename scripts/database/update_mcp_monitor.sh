#!/usr/bin/env bash
# Add MCP monitoring to an existing v5 installation.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PERSONA_ROOT="$PWD"
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
python_bin="${PYTHON_BIN:-$PWD/.venv/bin/python}"
if [[ ! -x "$python_bin" ]]; then python_bin="${PYTHON_BIN:-python3}"; fi
source scripts/database/gaussdb/env.sh "$python_bin"
exec "$python_bin" - "$@" <<'PY'
import argparse
from contextlib import closing
from personainsight.core.resources import DB_SCHEMA
from personainsight.migrations import ddl
from personainsight.repositories.database import connect
from personainsight.repositories.db_driver import atomic

parser = argparse.ArgumentParser(description="为已有 v5 应用库添加 MCP 调用监控")
parser.add_argument("--check", action="store_true", help="仅校验表、字段和索引")
args = parser.parse_args()
with closing(connect()) as conn, atomic(conn), conn.cursor() as cur:
    cur.execute("SET LOCAL statement_timeout = 15000")
    cur.execute("SELECT max(version) FROM spark_persona_core_schema_version")
    if cur.fetchone()[0] != 5:
        raise SystemExit("需要版本 5 的应用库，请先完成基础升级")
    if not args.check:
        cur.execute("SELECT pg_advisory_xact_lock(2026,1)")
        cur.execute(ddl("08_mcp.sql"))
    cur.execute("SELECT id,tenant_id,called_at,uid,w3id,client_id,tool_name,status,duration_ms,result_count,requested_fields,returned_fields,error_code,request_id FROM spark_persona_core_mcp_call_log LIMIT 0")
    cur.execute("SELECT tenant_id,hour_at,uid,w3id,client_id,tool_name,status,bucket_ms,calls,total_ms FROM spark_persona_core_mcp_hourly LIMIT 0")
    cur.execute("""SELECT count(*) FROM pg_indexes WHERE schemaname=current_schema()
        AND tablename='spark_persona_core_mcp_call_log' AND indexname IN ('mcp_calls_user','mcp_calls_time')""")
    if cur.fetchone()[0] != 2:
        raise SystemExit("监控索引不完整")
print(f"{DB_SCHEMA} MCP 调用监控表及索引检查通过")
PY
