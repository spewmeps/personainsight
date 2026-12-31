"""DB-API selection and compatibility for the project's two client libraries."""

import ctypes
import os
import sys
from functools import lru_cache
from importlib import import_module
from itertools import batched
from threading import Lock

import psycopg2
from psycopg2 import extras

from personainsight.core.config import ROOT

_lock = Lock()


def use_gaussdb():
    name = os.getenv("MEM0_DB_DRIVER", "psycopg2").strip().lower()
    if name not in ("psycopg2", "gaussdb"):
        raise ValueError("MEM0_DB_DRIVER 仅支持 psycopg2 或 gaussdb")
    return name == "gaussdb"


def gaussdb_lib_dir():
    path = os.getenv("MEM0_GAUSSDB_LIB_DIR")
    if path and use_gaussdb():
        return (ROOT / path).resolve()
    return None


@lru_cache(maxsize=1)
def _load_gaussdb():
    directory = gaussdb_lib_dir()
    offline = directory and (directory / ".persona-gaussdb-kit").is_file()
    if offline:
        # Conda's RPATH may pick its own unversioned OpenSSL before LD_LIBRARY_PATH.
        # Preload the verified kit in dependency order, local to this process.
        for name in ("libcrypto.so", "libssl.so", "libpq.so.5"):
            client = ctypes.CDLL(str(directory / name), mode=ctypes.RTLD_LOCAL)
    try:
        import gaussdb
    except ModuleNotFoundError as exc:
        if exc.name != "gaussdb":
            raise
        raise RuntimeError(
            "请在当前 Python 环境安装 gaussdb，参阅 docs/deployment/gaussdb-driver.md"
        ) from exc
    if offline:
        from gaussdb.pq._pq_ctypes import pq

        if gaussdb.pq.__impl__ != "python" or pq._handle != client._handle:
            raise RuntimeError("gaussdb 未使用离线包中的 libpq，已停止连接")
    from gaussdb.types.composite import TupleDumper

    class InList(TupleDumper):
        # Existing statements use IN %s, including composite keys. Delegate
        # quoting of every element to the driver's own literal adapter.
        def quote(self, obj):
            return b"(" + b",".join(self._tx.as_literal(v) for v in obj) + b")"

    gaussdb.adapters.register_dumper(tuple, InList)
    return gaussdb


def driver():
    if not use_gaussdb():
        return psycopg2
    with _lock:
        return _load_gaussdb()


def sql_module():
    return import_module(driver().__name__ + ".sql")


def is_database_error(exc):
    vendor = sys.modules.get("gaussdb")
    return isinstance(exc, psycopg2.Error) or (
        vendor is not None and isinstance(exc, vendor.Error)
    )


def sqlstate(exc):
    return getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)


def atomic(conn):
    # Psycopg 3 closes a connection on context exit, including pooled ones.
    return conn.transaction() if use_gaussdb() else conn


def json_param(value):
    if not use_gaussdb():
        return extras.Json(value)
    driver()
    from gaussdb.types.json import Jsonb

    return Jsonb(value)


def execute_values(cur, sql, rows, template=None, page_size=100):
    if not use_gaussdb():
        return extras.execute_values(
            cur, sql, rows, template=template, page_size=page_size
        )
    if sql.count("%s") != 1 or page_size < 1:
        raise ValueError("批量 SQL 需要一个 VALUES 占位符和正整数分页大小")

    for page in batched(rows, page_size):
        pattern = template or "(" + ",".join(["%s"] * len(page[0])) + ")"
        query = sql.replace("%s", ",".join([pattern] * len(page)))
        cur.execute(query, [value for row in page for value in row])
