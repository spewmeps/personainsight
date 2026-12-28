#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
umask 077
if [[ -n ${PYTHON:-} ]]; then
  python_bin=$PYTHON
elif [[ -x .venv/bin/python ]]; then
  python_bin=.venv/bin/python
elif [[ -n ${VIRTUAL_ENV:-} ]]; then
  python_bin="$VIRTUAL_ENV/bin/python"
elif [[ -n ${CONDA_PREFIX:-} && ${CONDA_DEFAULT_ENV:-} != base ]]; then
  python_bin="$CONDA_PREFIX/bin/python"
else
  python_bin=$(command -v python3 || command -v python)
fi
export PYTHONPATH="$PWD/personainsight-api/src${PYTHONPATH:+:$PYTHONPATH}"
exec "$python_bin" -u - "$@" <<'PY'
import argparse
from contextlib import closing

parser = argparse.ArgumentParser(
    prog="bash example/check_worker_22p02.sh",
    description="只读检查 Worker 首次扫描的字段及时间转换。可能全表扫描，请低峰运行。",
)
parser.add_argument("--details", action="store_true",
                    help="显示数据库错误首行及最多 30 条可疑记录的编号和时间，分享前请脱敏")
args = parser.parse_args()

from personainsight.core.resources import DB_SCHEMA, SPARK_SCHEMA
from personainsight.repositories.database import connect
from personainsight.repositories.db_driver import atomic, sqlstate
from personainsight.repositories.spark import FEED, PROFILE

failures = []


def check(title, query, params=None):
    print(f"\n== {title} ==")
    try:
        with atomic(conn), conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute(query, params)
            rows = cur.fetchall()
            print(" | ".join(column[0] for column in cur.description))
            for row in rows:
                print(" | ".join(str(value) if value is not None else "NULL" for value in row))
            if not rows:
                print("无匹配记录")
            return rows
    except Exception as exc:
        failures.append(title)
        print(f"失败：{type(exc).__name__} SQLSTATE={sqlstate(exc) or '未知'}")
        if args.details:
            print(str(exc).partition("\n")[0][:500])


def suspicious(title, table, fields, condition):
    projection = fields if args.details else "count(*) AS suspect_count"
    limit = " LIMIT 30" if args.details else ""
    check(title, f"SELECT {projection} FROM {table} WHERE {condition}{limit}")


print(f"应用模式={DB_SCHEMA} 来源模式={SPARK_SCHEMA}，只读检查，不启动 Worker")
try:
    connection = connect()
except Exception as exc:
    raise SystemExit(f"连接失败：{type(exc).__name__} SQLSTATE={sqlstate(exc) or '未知'}，"
                     "请检查数据库连接、驱动和应用模式权限") from None

with closing(connection) as conn:
    check("数据库环境", "SELECT current_database(), current_user, current_schema(), version()")
    check("会话时区", "SHOW TIME ZONE")
    columns = check("来源表和应用表结构", """
        SELECT table_schema, table_name, column_name, data_type, character_maximum_length
        FROM information_schema.columns
        WHERE (table_schema = %s AND table_name IN (
            'spark_ai_assistant_user_portrait', 'spark_ai_assistant_user_portrait_feed'))
           OR (table_schema = %s AND table_name IN (
            'spark_persona_core_profile_user_activity', 'spark_persona_core_sync_user_state',
            'spark_persona_core_schedule_queue'))
        ORDER BY table_schema, table_name, ordinal_position
    """, (SPARK_SCHEMA, DB_SCHEMA))
    if columns is not None and len({row[:2] for row in columns}) != 5:
        failures.append("表不齐全")
        print("未查到全部 5 张表，请核对模式名和访问权限。")

    views = "type = 1 AND coalesce(del_flag, 0) = 0"
    check("行为表：浏览筛选", f"SELECT count(*) AS views FROM {FEED} WHERE {views}")
    check("行为表：按用户聚合浏览时间", f"""
        SELECT count(*) AS users, max(viewed) AS latest_epoch FROM (
            SELECT uid, max(extract(epoch FROM coalesce(update_time::timestamptz,
                                                       current_timestamp))) AS viewed
            FROM {FEED} WHERE {views} GROUP BY uid
        ) grouped_views
    """)
    suspicious("行为表：浏览时间格式初筛", FEED, "id, uid, update_time",
               views + """ AND update_time IS NOT NULL AND
               (trim(update_time::text) = '' OR
                trim(update_time::text) !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}')""")

    check("画像表：删除标记筛选",
          f"SELECT count(*) AS profiles FROM {PROFILE} WHERE coalesce(del_flag, 0) = 0")
    check("画像表：登录时间换算", f"""
        SELECT max(CASE WHEN last_login_time > 100000000000 THEN last_login_time / 1000
                        ELSE coalesce(last_login_time, 0) END) AS latest_login
        FROM {PROFILE} WHERE coalesce(del_flag, 0) = 0
    """)
    suspicious("画像表：非数字登录时间初筛", PROFILE, "uid, last_login_time",
               """last_login_time IS NOT NULL AND
               (trim(last_login_time::text) = '' OR trim(last_login_time::text) !~ '^[0-9]+$')""")

if failures:
    raise SystemExit("\n未通过：" + "、".join(failures) + "。请对照 doc/worker-startup-22p02.md 排查。")
print("\n查询执行成功。格式初筛仅供参考；若仍报错，按手册 3.3 检查关联、绑定参数和入队表。")
PY
