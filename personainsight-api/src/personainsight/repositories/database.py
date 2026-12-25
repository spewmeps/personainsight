"""Shared openGauss connection and transaction boundaries."""

import os
from contextlib import closing, contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

import psycopg2
from sqlalchemy.pool import QueuePool

from personainsight.core.config import number
from personainsight.core.credentials import RUNTIME
from personainsight.core.resources import DB_PORT


def connect():
    timeout = number("MEM0_DB_TIMEOUT", 5)
    if os.getenv("MEM0_DB_DSN"):
        return psycopg2.connect(os.environ["MEM0_DB_DSN"], connect_timeout=timeout)
    return psycopg2.connect(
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
            with conn, conn.cursor() as cur:
                token = _active.set(conn)
                try:
                    yield cur
                finally:
                    _active.reset(token)
        except (psycopg2.InterfaceError, psycopg2.OperationalError):
            handle.invalidate()
            raise


def initialize():
    from personainsight.repositories.changes import backfill

    with transaction() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(2026, 1)")
        cur.execute("""CREATE TABLE IF NOT EXISTS persona_migrations (
          version integer PRIMARY KEY, applied_at timestamptz DEFAULT current_timestamp)""")
        cur.execute("SELECT coalesce(max(version),0) FROM persona_migrations")
        version = cur.fetchone()[0]
        if version > 2:
            raise RuntimeError("数据库版本较新，拒绝降级")
        if version < 1:
            _baseline(cur)
            backfill(cur)
            cur.execute("INSERT INTO persona_migrations(version) VALUES(1)")
        if version < 2:
            cur.execute(
                (Path(__file__).parents[1] / "migrations/leases.sql").read_text()
            )
            cur.execute("INSERT INTO persona_migrations(version) VALUES(2)")


def _baseline(cur):
    cur.execute((Path(__file__).parents[1] / "migrations/schema.sql").read_text())
    cur.execute(
        (Path(__file__).parents[1] / "migrations/memory_compute_state.sql").read_text()
    )
    cur.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='site_pending' AND column_name='priority'"
    )
    if not cur.fetchone():
        cur.execute(
            "ALTER TABLE site_pending ADD COLUMN priority integer NOT NULL DEFAULT 1"
        )
    for column in ("created_at", "updated_at"):
        cur.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='site_jobs' AND column_name=%s",
            (column,),
        )
        if not cur.fetchone():
            cur.execute(f"ALTER TABLE site_jobs ADD COLUMN {column} timestamptz")
            cur.execute(
                f"ALTER TABLE site_jobs ALTER COLUMN {column} SET DEFAULT current_timestamp"
            )
    cur.execute(
        (Path(__file__).parents[1] / "migrations/profile_schedule.sql").read_text()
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
