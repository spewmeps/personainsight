"""Shared openGauss connection and transaction boundaries."""

import os
from contextlib import closing, contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

from sqlalchemy.pool import QueuePool

from personainsight.core.config import number
from personainsight.core.credentials import RUNTIME
from personainsight.core.resources import DB_PORT
from personainsight.migrations import collection_name, create_vector_table, ddl
from personainsight.migrations.spark_tables import rename_tables
from personainsight.repositories.db_driver import atomic, driver, use_gaussdb

SCHEMA_VERSION = 4


def connect():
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
        dbname="mem0",
        user="mem0app",
        connect_timeout=timeout,
        password=Path(os.getenv("MEM0_DB_PASSWORD_FILE") or RUNTIME / "og.password")
        .read_text()
        .strip(),
    )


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
        if version < SCHEMA_VERSION:
            # Earlier site tables can lack columns referenced by the new indexes.
            if version < 1:
                _patch_legacy_tables(cur)
            for filename in (
                "01_auth.sql",
                "02_source.sql",
                "03_sync.sql",
                "04_memory.sql",
                "05_profile.sql",
                "06_schedule.sql",
                "07_auth.sql",
                "08_audit.sql",
            ):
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
