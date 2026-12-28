"""Expand the gsql entry point into a standalone openGauss installation script."""

import argparse
import re
from pathlib import Path
from textwrap import indent

DB = Path(__file__).resolve().parents[2] / "db"

HEADER = """-- PersonaInsight 首次安装合集，使用 openGauss 管理账号整份执行。
-- 预先创建数据库及 {user}、spark 角色。应用模式 {schema} 必须为空。
-- 默认 text-embedding-v4，1024 维。两张外部来源表已存在时原样保留。
-- 由 python3 scripts/database/build_init_sql.py 生成，请修改模块文件后重新生成。
BEGIN;
SELECT pg_advisory_xact_lock(2026, 1);
CREATE SCHEMA IF NOT EXISTS {schema} AUTHORIZATION {user};
SET LOCAL search_path TO {schema};
"""

SOURCES = """
-- 两张来源表均已存在时跳过整个来源模块，包括权限、索引和触发器。
DO $sources$
DECLARE
    existing_tables integer;
BEGIN
    SELECT count(*) INTO existing_tables FROM pg_tables
    WHERE schemaname='{source_schema}' AND tablename IN
        ('spark_ai_assistant_user_portrait','spark_ai_assistant_user_portrait_feed');
    IF existing_tables = 1 THEN
        RAISE EXCEPTION 'Incomplete {source_schema} source schema. Check both source tables.';
    ELSIF existing_tables = 0 THEN
{source_sql}
    END IF;
END $sources$;
"""


def vector_sql(entry):
    values = dict(re.findall(r"^\\set (\w+) (\w+)$", entry, re.MULTILINE))
    text = (DB / "core/09_vector.sql").read_text().strip()
    if text.startswith("-- gsql "):
        text = text.partition("\n")[2]
    for key, value in values.items():
        text = text.replace(":" + key, value)
    return text


def build_navicat():
    sql = vector_sql((DB / "init.sql").read_text())
    return (
        "-- PersonaInsight / text-embedding-v4 / 1024 维。请在与 01 至 08 相同的应用模式下整份执行。\n"
        f"BEGIN;\n{sql}\nCOMMIT;\n"
    )


def source_sql(source_schema, user):
    # The non-login owner role stays spark even when its schema changes.
    sql = (DB / "external/spark.sql").read_text().strip()
    return re.sub(
        r"\bspark(?=\.| AUTHORIZATION| TO )|\bmem0app\b",
        lambda m: source_schema if m[0] == "spark" else user,
        sql,
    )


def build(schema="mem0app", user="mem0app", source_schema="spark"):

    entry = (DB / "init.sql").read_text()

    def include(match):
        path = match[1]
        text = (
            vector_sql(entry)
            if path == "core/09_vector.sql"
            else (DB / path).read_text()
        )
        return f"\n-- {path}\n{text.strip()}"

    app = entry[entry.index("DO $$") :].strip().removesuffix("COMMIT;")
    app = re.sub(r"^\\ir (\S+)$", include, app, flags=re.MULTILINE)
    # DBA execution must leave the application role in control of its own tables.
    names = re.findall(r"^CREATE TABLE (?:IF NOT EXISTS )?(\w+)", app, re.MULTILINE)
    owners = "\n".join(
        f"ALTER TABLE {schema}.{name} OWNER TO {user};" for name in names
    )

    source = source_sql(source_schema, user)
    source = source.removeprefix("BEGIN;").removesuffix("COMMIT;").strip()
    # Only create new objects. Never replace an existing function or trigger.
    source = re.sub(r"^DROP TRIGGER IF EXISTS .*?;\n", "", source, flags=re.MULTILINE)
    source = source.replace("CREATE OR REPLACE FUNCTION", "CREATE FUNCTION")
    return (
        HEADER.format(schema=schema, user=user)
        + app
        + "\n-- 应用表属主\n"
        + owners
        + "\n"
        + SOURCES.format(
            source_schema=source_schema.strip('"'),
            source_sql=indent(source, "        "),
        )
        + "\nCOMMIT;\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--configured", action="store_true", help="按 .env 输出安装 SQL")
    mode.add_argument("--source", action="store_true", help="按 .env 输出来源表 SQL")
    args = parser.parse_args()
    if args.configured or args.source:
        from personainsight.core.resources import DB_SCHEMA, DB_USER, SPARK_SCHEMA

        schema, user, source = (f'"{v}"' for v in (DB_SCHEMA, DB_USER, SPARK_SCHEMA))
        print(source_sql(source, user) if args.source else build(schema, user, source))
    else:
        # The checked-in installation bundle must be reproducible on every host.
        (DB / "init_all.sql").write_text(build(), encoding="utf-8")
        (DB / "09_vector_navicat.sql").write_text(build_navicat(), encoding="utf-8")
