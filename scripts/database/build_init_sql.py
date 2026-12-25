"""Expand the gsql entry point into a standalone openGauss installation script."""

import re
from pathlib import Path
from textwrap import indent

DB = Path(__file__).resolve().parents[2] / "db"

HEADER = """-- PersonaInsight 首次安装合集，使用 openGauss 管理账号整份执行。
-- 预先创建数据库及 mem0app、spark 角色。应用模式 mem0app 必须为空。
-- 默认 text-embedding-v4，1024 维。两张外部来源表已存在时原样保留。
-- 由 python3 scripts/database/build_init_sql.py 生成，请修改模块文件后重新生成。
BEGIN;
SELECT pg_advisory_xact_lock(2026, 1);
CREATE SCHEMA IF NOT EXISTS mem0app AUTHORIZATION mem0app;
SET LOCAL search_path TO mem0app;
"""

SOURCES = """
-- 两张来源表均已存在时跳过整个来源模块，包括权限、索引和触发器。
DO $sources$
DECLARE
    existing_tables integer;
BEGIN
    SELECT count(*) INTO existing_tables FROM pg_tables
    WHERE schemaname='spark2012' AND tablename IN
        ('spark_ai_assistant_user_portrait','spark_ai_assistant_user_portrait_feed');
    IF existing_tables = 1 THEN
        RAISE EXCEPTION 'Incomplete spark2012 source schema. Check both source tables.';
    ELSIF existing_tables = 0 THEN
{source_sql}
    END IF;
END $sources$;
"""


def vector_sql(entry):
    values = dict(re.findall(r"^\\set (\w+) (\w+)$", entry, re.M))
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


def build():
    entry = (DB / "init.sql").read_text()

    def include(match):
        path = match[1]
        text = vector_sql(entry) if path == "core/09_vector.sql" else (DB / path).read_text()
        return f"\n-- {path}\n{text.strip()}"

    app = entry[entry.index("DO $$") :].strip().removesuffix("COMMIT;")
    app = re.sub(r"^\\ir (\S+)$", include, app, flags=re.M)
    # DBA execution must leave the application role in control of its own tables.
    names = re.findall(r"^CREATE TABLE (?:IF NOT EXISTS )?(\w+)", app, re.M)
    owners = "\n".join(
        f"ALTER TABLE mem0app.{name} OWNER TO mem0app;" for name in names
    )

    source = (DB / "external/spark.sql").read_text().strip()
    source = source.removeprefix("BEGIN;").removesuffix("COMMIT;").strip()
    # Only create new objects. Never replace an existing function or trigger.
    source = re.sub(r"^DROP TRIGGER IF EXISTS .*?;\n", "", source, flags=re.M)
    source = source.replace("CREATE OR REPLACE FUNCTION", "CREATE FUNCTION")
    return (
        HEADER
        + app
        + "\n-- 应用表属主\n"
        + owners
        + "\n"
        + SOURCES.format(source_sql=indent(source, "        "))
        + "\nCOMMIT;\n"
    )


if __name__ == "__main__":
    (DB / "init_all.sql").write_text(build(), encoding="utf-8")
    (DB / "09_vector_navicat.sql").write_text(build_navicat(), encoding="utf-8")
