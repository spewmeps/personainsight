"""Shared openGauss connection and transaction boundaries."""

import os
import re
from contextlib import closing, contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

from sqlalchemy.pool import QueuePool

from personainsight.core.config import number
from personainsight.core.credentials import RUNTIME
from personainsight.core.resources import DB_NAME, DB_PORT, DB_SCHEMA, DB_USER
from personainsight.migrations import collection_name, create_vector_table, ddl
from personainsight.migrations.spark_tables import rename_plan, rename_tables
from personainsight.repositories.db_driver import atomic, driver, use_gaussdb

SCHEMA_VERSION = 5
APP_MODULES = (
    "01_auth.sql",
    "02_source.sql",
    "03_sync.sql",
    "04_memory.sql",
    "05_profile.sql",
    "06_schedule.sql",
    "07_auth.sql",
    "08_mcp.sql",
)


def _open_connection():
    timeout = number("MEM0_DB_TIMEOUT", 5)
    dbapi = driver()
    if use_gaussdb():
        if not os.getenv("MEM0_DB_DSN"):
            raise ValueError("GaussDB 需要配置 MEM0_DB_DSN")
        return dbapi.connect(
            os.environ["MEM0_DB_DSN"],
            connect_timeout=timeout,
            cursor_factory=dbapi.ClientCursor,
            prepare_threshold=None,
        )
    if os.getenv("MEM0_DB_DSN"):
        return dbapi.connect(os.environ["MEM0_DB_DSN"], connect_timeout=timeout)
    return dbapi.connect(
        host=os.getenv("MEM0_SOCKET_DIR") or str(RUNTIME / "og8/db"),
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        connect_timeout=timeout,
        password=Path(os.getenv("MEM0_DB_PASSWORD_FILE") or RUNTIME / "og.password")
        .read_text()
        .strip(),
    )


def connect():
    conn = _open_connection()
    try:
        with atomic(conn), conn.cursor() as cur:
            cur.execute(f'SET search_path TO "{DB_SCHEMA}", public')
            # A missing or inaccessible schema silently falls through to public.
            cur.execute("SELECT current_schema()")
            if cur.fetchone()[0] != DB_SCHEMA:
                raise RuntimeError(f"MEM0_DB_SCHEMA={DB_SCHEMA} 不存在或无访问权限")
    except BaseException:
        conn.close()
        raise
    return conn


@lru_cache(maxsize=1)
def pool():
    return QueuePool(
        connect,
        pool_size=number("MEM0_POOL_SIZE", 4),
        max_overflow=number("MEM0_POOL_OVERFLOW", 6),
        timeout=number("MEM0_POOL_TIMEOUT", 10),
        recycle=300,
    )


# SDK calls the vector and history adapters separately in one synchronous request.
# Each adapter owns its cursor, while the outer scope owns commit or rollback.
_active = ContextVar("opengauss_transaction", default=None)


@contextmanager
def transaction():
    parent = _active.get()
    if parent is not None:
        with parent.cursor() as cur:
            yield cur
        return
    with closing(pool().connect()) as handle:
        conn = handle.dbapi_connection
        try:
            with atomic(conn), conn.cursor() as cur:
                token = _active.set(conn)
                try:
                    yield cur
                finally:
                    _active.reset(token)
        except (driver().InterfaceError, driver().OperationalError):
            handle.invalidate()
            raise


def initialize(*, fresh_only=False):
    from personainsight.repositories.changes import backfill

    with transaction() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(2026, 1)")
        if fresh_only:
            cur.execute(
                "SELECT 1 FROM pg_tables WHERE schemaname=current_schema() LIMIT 1"
            )
            if cur.fetchone():
                raise RuntimeError("首次建表需要空的应用模式，已有库请使用正常启动流程")
        else:
            rename_tables(cur)
        cur.execute(ddl("01_system.sql"))
        cur.execute(
            "SELECT coalesce(max(version),0) FROM spark_persona_core_schema_version"
        )
        version = cur.fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError("数据库版本较新，拒绝降级")
        if version == SCHEMA_VERSION:
            cur.execute(
                "SELECT count(*) FROM pg_tables WHERE schemaname=current_schema() AND tablename IN ('spark_persona_core_mcp_call_log','spark_persona_core_mcp_hourly')"
            )
            if cur.fetchone()[0] != 2:
                cur.execute(ddl("08_mcp.sql"))
            cur.execute(
                """SELECT 1 FROM pg_tables WHERE schemaname=current_schema()
                   AND tablename='spark_persona_core_memory_retrieval_daily'"""
            )
            if not cur.fetchone():
                cur.execute(ddl("04_memory.sql"))
        else:
            # Earlier site tables can lack columns referenced by the new indexes.
            if version < 1:
                _patch_legacy_tables(cur)
            for filename in APP_MODULES:
                cur.execute(ddl(filename))
            if version < 1:
                backfill(cur)
            dimensions = number("VECTOR_DIMENSION", 1024)
            model = os.getenv("EMBEDDING_MODEL") or "text-embedding-v4"
            create_vector_table(cur, collection_name(model, dimensions), dimensions)
            for revision in range(version + 1, SCHEMA_VERSION + 1):
                cur.execute(
                    "INSERT INTO spark_persona_core_schema_version(version) VALUES(%s)",
                    (revision,),
                )


def _patch_legacy_tables(cur):
    cur.execute("SELECT tablename FROM pg_tables WHERE schemaname=current_schema()")
    tables = {row[0] for row in cur}
    cur.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='spark_persona_core_sync_pending_user' AND column_name='priority'"
    )
    if not cur.fetchone() and "spark_persona_core_sync_pending_user" in tables:
        cur.execute(
            "ALTER TABLE spark_persona_core_sync_pending_user ADD COLUMN priority integer NOT NULL DEFAULT 1"
        )
    if "spark_persona_core_sync_task" not in tables:
        return
    for column in ("created_at", "updated_at"):
        cur.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='spark_persona_core_sync_task' AND column_name=%s",
            (column,),
        )
        if not cur.fetchone():
            cur.execute(
                f"ALTER TABLE spark_persona_core_sync_task ADD COLUMN {column} timestamptz"
            )
            cur.execute(
                f"ALTER TABLE spark_persona_core_sync_task ALTER COLUMN {column} SET DEFAULT current_timestamp"
            )


def owner_id(scope, uid):
    return f"{scope}:{uid}"


def legacy_files():
    from personainsight.core.config import data_dir

    return [
        p
        for p in (
            RUNTIME / "admin.sqlite",
            RUNTIME / "history.sqlite",
            *sorted(data_dir().glob("*.sqlite")),
        )
        if p.exists()
    ]


def ensure_demo_tables(progress, *, upgrade_v4=False):
    """Bootstrap application tables. Only API startup opts into the additive v5 upgrade."""
    dimensions = number("VECTOR_DIMENSION", 1024)
    vector = collection_name(
        os.getenv("EMBEDDING_MODEL") or "text-embedding-v4", dimensions
    )
    modules = {}
    for filename in ("01_system.sql", *APP_MODULES):
        modules[filename] = set(
            re.findall(
                r"^CREATE TABLE IF NOT EXISTS (\w+)", ddl(filename), re.MULTILINE
            )
        )
    expected = {vector}.union(*modules.values())
    progress("连接数据库，检查应用表")
    with transaction() as cur:
        cur.execute("SELECT current_database(), current_schema()")
        db, schema = cur.fetchone()
        if not schema:
            raise RuntimeError("未选择可用的数据库模式")
        progress(f"数据库={db} 模式={schema}，等待初始化锁")
        cur.execute("SELECT pg_advisory_xact_lock(2026, 1)")
        cur.execute("SELECT tablename FROM pg_tables WHERE schemaname=current_schema()")
        tables = {row[0] for row in cur}
        missing = expected - tables
        if rename_plan(tables):
            raise RuntimeError(
                "发现旧版应用表，请先按安装指南升级，Demo 不自动迁移旧库"
            )
        version = 0
        if "spark_persona_core_schema_version" in tables:
            cur.execute(
                "SELECT coalesce(max(version),0) FROM spark_persona_core_schema_version"
            )
            version = cur.fetchone()[0]
        # v5 only adds source_overview in 02_source.sql. Never extend this
        # exception to future migrations or to legacy table renames.
        upgrading = upgrade_v4 and version == 4 and SCHEMA_VERSION == 5
        if upgrading:
            progress("应用表版本 4 → 5，检查并补建用户总览统计表")
        elif version not in (0, SCHEMA_VERSION):
            raise RuntimeError(
                f"应用表版本 {version} 与当前版本 {SCHEMA_VERSION} 不匹配，请先核对版本"
            )
        for filename, names in modules.items():
            if names & missing:
                progress("补建 " + ", ".join(sorted(names & missing)))
                cur.execute(ddl(filename))
        if vector in missing:
            progress(f"补建向量表 {vector} 及索引")
            create_vector_table(cur, vector, dimensions, progress=progress)
        if upgrading:
            # A manually pre-created table may have the right name but lack fields.
            cur.execute(
                """SELECT owner_id, instance, revision, config_id, version_day,
                          version, expires_at, watermark, joined_on, last_active,
                          display_name, w3id, department, active_days
                   FROM spark_persona_core_source_overview LIMIT 0"""
            )
        if not version or upgrading:
            for revision in range(version + 1, SCHEMA_VERSION + 1):
                cur.execute(
                    "INSERT INTO spark_persona_core_schema_version(version) VALUES(%s)",
                    (revision,),
                )
    if upgrading:
        progress("应用表已升级到版本 5")
    progress(f"应用表检查完成，共 {len(expected)} 张，本次补建 {len(missing)} 张")
