"""Offline, one-time import. Stop API and workers before running this command."""

import os
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from psycopg2.extras import register_uuid

from personainsight.core.config import configure
from personainsight.core.credentials import RUNTIME
from personainsight.migrations.spark_tables import (
    ADMIN,
    COLUMN_NAMES,
    HISTORY,
    OLD_NAMES,
)
from personainsight.providers.memory.mem0.upstream import install_handlers
from personainsight.repositories.database import (
    initialize,
    legacy_files,
    owner_id,
    transaction,
)
from personainsight.repositories.db_driver import execute_values, use_gaussdb

SITE = ("docs", "settings", "jobs", "pending")


def normalize(row):
    def value(v):
        # UUID values are registered per psycopg2 connection.
        if isinstance(v, UUID):
            return v.hex
        if isinstance(v, datetime):
            return (
                v.astimezone(UTC).replace(tzinfo=None) if v.tzinfo else v
            ).isoformat(" ", timespec="microseconds")
        return v

    return tuple(map(value, row))


def migrate():
    configure()
    files = legacy_files()
    if not files:
        print("No legacy files")
        return
    pid = RUNTIME / "mem0.pid"
    if pid.exists() and Path(f"/proc/{int(pid.read_text())}/cmdline").exists():
        raise RuntimeError("Stop Mem0 before migration")
    install_handlers()
    from server_state import initialize_admin

    initialize()
    initialize_admin()
    backup = RUNTIME / ("sqlite-backup-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    backup.mkdir(mode=0o700)
    print("Backup:", backup)
    rows = defaultdict(list)
    columns = {}
    with transaction() as cur:
        for table in HISTORY:
            cur.execute(
                f"CREATE TABLE IF NOT EXISTS spark_persona_core_archive_{table} (scope text, LIKE {OLD_NAMES[table]} EXCLUDING DEFAULTS, PRIMARY KEY(scope,id))"
            )
    for path in files:
        tables = (
            ADMIN
            if path == RUNTIME / "admin.sqlite"
            else HISTORY
            if path == RUNTIME / "history.sqlite"
            else SITE
        )
        with (
            closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source,
            closing(sqlite3.connect(backup / path.name)) as copy,
        ):
            source.backup(copy)
            if copy.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError(path.name)
            names = {
                r[0]
                for r in copy.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            archived = tables is SITE and names == set(HISTORY)
            if archived:
                tables = HISTORY
            if names - set(tables):
                raise ValueError(names - set(tables))
            for table in tables:
                if table not in names:
                    continue
                target = (
                    OLD_NAMES["site_" + table] if tables is SITE else OLD_NAMES[table]
                )
                result = copy.execute(f'SELECT * FROM "{table}" ORDER BY rowid')
                fields = [d[0] for d in result.description]
                if tables is SITE:
                    fields[0] = "owner_id"
                    if table == "jobs":
                        fields = [COLUMN_NAMES.get(key, key) for key in fields]
                if archived:
                    target = "spark_persona_core_archive_" + table
                    fields = ["scope", *fields, "ordinal"]
                if columns.setdefault(target, fields) != fields:
                    raise ValueError(target)
                for position, row in enumerate(result):
                    if archived:
                        row = (path.stem, *row, position)
                    if tables is SITE:
                        row = (owner_id(path.stem, row[0]), *row[1:])
                    rows[target].append(row)
    with transaction() as cur:
        if not use_gaussdb():
            register_uuid(conn_or_curs=cur.connection)
        cur.execute("SET LOCAL TIME ZONE 'UTC'")
        cur.execute(
            "LOCK TABLE "
            + ",".join(columns)
            + ",spark_persona_core_source_revision IN ACCESS EXCLUSIVE MODE"
        )
        for table, fields in columns.items():
            cur.execute(f"SELECT 1 FROM {table} LIMIT 1")
            if cur.fetchone():
                raise RuntimeError(f"Target {table} not empty")
            names = ",".join('"' + field.replace('"', '""') + '"' for field in fields)
            execute_values(cur, f"INSERT INTO {table} ({names}) VALUES %s", rows[table])
            cur.execute(f"SELECT {names} FROM {table}")

            def expected(row, table=table, fields=fields):
                return tuple(
                    datetime.fromisoformat(v).isoformat(" ", timespec="microseconds")
                    if k.endswith("_at")
                    and k != "next_retry_at"
                    and v
                    and table not in {OLD_NAMES[name] for name in HISTORY}
                    and not table.startswith("spark_persona_core_archive_")
                    else v
                    for k, v in zip(fields, row)
                )

            if Counter(map(normalize, cur)) != Counter(map(expected, rows[table])):
                raise ValueError(f"Verification failed: {table}")
            print(table, len(rows[table]), "verified")
        cur.execute(
            "INSERT INTO spark_persona_core_source_revision(owner_id) SELECT DISTINCT owner_id FROM spark_persona_core_sync_user_state"
        )
    originals = backup / "originals"
    originals.mkdir()
    for path in files:
        for suffix in ("", "-wal", "-shm", "-journal"):
            old = path.with_name(path.name + suffix)
            if old.exists():
                old.rename(originals / old.name)
    print("Migrated", len(files), "files")


if __name__ == "__main__":
    os.umask(0o077)
    migrate()
