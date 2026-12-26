"""DB-API selection and compatibility for the project's two client libraries."""

import ctypes
import hashlib
import os
import sys
import tarfile
import tempfile
import zipfile
from functools import lru_cache
from importlib import import_module
from io import BytesIO
from itertools import batched
from pathlib import Path
from threading import Lock

import psycopg2
from psycopg2 import extras

from personainsight.core.config import ROOT

# The driver directory may be a read-only mount. Trust only these tested artifacts.
WHEEL = "gaussdb-1.0.4-py3-none-any.whl"
HASHES = {
    "Centralized.tar.gz": "ee12eafb8be197b544251248bf0c597985da8b2f9e4fb2afd6a399a02b132526",
    "Distributed.tar.gz": "0ab12571c6950b564e6a0af4d2f9d64176940a4266efc433e9c83fad52f3cc9e",
    WHEEL: "a7c9270a94ec0cf7d63336bbb301e7322d87773c00342c7444c627d7d6afcae4",
}
_lock = Lock()


def use_gaussdb():
    name = os.getenv("MEM0_DB_DRIVER", "psycopg2").strip().lower()
    if name not in ("psycopg2", "gaussdb"):
        raise ValueError("MEM0_DB_DRIVER 仅支持 psycopg2 或 gaussdb")
    return name == "gaussdb"


def driver_dir():
    return ROOT / (os.getenv("MEM0_GAUSSDB_DRIVER_DIR") or ".runtime/gaussdb-check")


def _verified(filename):
    path = driver_dir() / filename
    if not path.is_file():
        raise RuntimeError(f"缺少 {path}，请参阅 docs/deployment/gaussdb-driver.md")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != HASHES[filename]:
        raise RuntimeError(f"GaussDB 文件校验失败：{filename}")
    return BytesIO(data)


@lru_cache(maxsize=1)
def _load_gaussdb():
    mode = os.getenv("MEM0_GAUSSDB_MODE", "")
    if mode not in ("Distributed", "Centralized"):
        raise ValueError("MEM0_GAUSSDB_MODE 请指定 Distributed 或 Centralized")
    if "gaussdb" in sys.modules:
        raise RuntimeError("GaussDB 已被其他模块加载，无法确认驱动来源，请重启进程")
    tmp = tempfile.TemporaryDirectory(
        prefix="persona-gaussdb-", dir=os.getenv("PERSONA_GAUSSDB_TMPDIR") or None
    )
    root = Path(tmp.name)
    with tarfile.open(fileobj=_verified(mode + ".tar.gz"), mode="r:gz") as archive:
        archive.extractall(root, filter="data")
    with zipfile.ZipFile(_verified(WHEEL)) as wheel:
        wheel.extractall(root)

    # Load private dependencies in order without changing LD_LIBRARY_PATH for
    # the application or its children. Conda can otherwise select its own SSL.
    libs = [
        ctypes.CDLL(str(root / "lib" / name), mode=ctypes.RTLD_LOCAL)
        for name in (
            "libcrypto.so",
            "libssl.so",
            "libkrb5support.so.0",
            "libcom_err.so.3",
            "libk5crypto.so.3",
            "libkrb5.so.3",
            "libgssapi_krb5.so.2",
            "libgssrpc.so.4",
            "libpq.so.5",
        )
    ]
    # The pinned Python wrapper uses find_library("pq"), which can select a
    # system PostgreSQL ABI even after loading libpq.so.5.5. Bind only the
    # temporary copy to the exact verified file. Never patch process-wide ctypes.
    wrapper = root / "gaussdb/pq/_pq_ctypes.py"
    source = wrapper.read_text()
    marker = "libname = find_libpq_full_path()"
    if source.count(marker) != 1:
        raise RuntimeError("无法定位 GaussDB libpq 加载入口")
    wrapper.write_text(source.replace(marker, f"libname = {libs[-1]._name!r}"))
    sys.path.insert(0, str(root))
    try:
        import gaussdb
        from gaussdb.pq._pq_ctypes import pq
        from gaussdb.types.composite import TupleDumper
    finally:
        sys.path.remove(str(root))
    if gaussdb.pq.__impl__ != "python" or pq._handle != libs[-1]._handle:
        raise RuntimeError("GaussDB 未使用指定的华为 libpq，已停止连接")

    class InList(TupleDumper):
        # Existing statements use IN %s, including composite keys. Delegate
        # quoting of every element to the driver's own literal adapter.
        def quote(self, obj):
            return b"(" + b",".join(self._tx.as_literal(v) for v in obj) + b")"

    gaussdb.adapters.register_dumper(tuple, InList)
    return gaussdb, tmp, libs


def driver():
    if not use_gaussdb():
        return psycopg2
    with _lock:
        return _load_gaussdb()[0]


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
