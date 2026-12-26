"""Versioned site writes. The caller holds the owner's revision row until commit."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from personainsight.core.config import digest, encode


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    op: Literal["INSERT", "UPDATE", "DELETE"]
    id: str = Field(min_length=1, max_length=256)
    version: int = Field(ge=1, le=2**63 - 1)
    body: dict | None = None


def record(site, key, op, body=None, version=None):
    if version is None:
        version = 1 if op == "INSERT" else current(site, key) + 1
    site.execute(
        """INSERT INTO spark_persona_core_source_change_log(owner_id,source_id,source_version,operation,checksum)
        VALUES(%s,%s,%s,%s,%s)""",
        (site.owner, key, version, op, digest(body)),
    )
    site.execute(
        """INSERT INTO spark_persona_core_sync_source_state(owner_id,source_id,source_version,deleted)
        VALUES(%s,%s,%s,%s) ON DUPLICATE KEY UPDATE
        source_version=excluded.source_version,deleted=excluded.deleted""",
        (site.owner, key, version, op == "DELETE"),
    )


def current(site, key):
    row = site.execute(
        "SELECT source_version FROM spark_persona_core_sync_source_state WHERE owner_id=%s AND source_id=%s",
        (site.owner, key),
    ).fetchone()
    return row[0] if row else 0


def apply(site, items):
    if not isinstance(items, list) or not 1 <= len(items) <= 100:
        raise ValueError("每批 1–100 条")
    accepted = 0
    with site.write():
        for raw in items:
            change = Change.model_validate(raw)
            key, op, version, body = change.id, change.op, change.version, change.body
            if (op == "DELETE") != (body is None):
                raise ValueError("新增与更新必须包含 body，删除不传 body")
            prior = site.execute(
                """SELECT operation,checksum FROM spark_persona_core_source_change_log
              WHERE owner_id=%s AND source_id=%s AND source_version=%s""",
                (site.owner, key, version),
            ).fetchone()
            if prior:
                if prior != (op, digest(body)):
                    raise ValueError("VersionConflict")
                continue
            previous = current(site, key)
            if (
                version != previous + 1
                or (op == "INSERT") != (previous == 0)
                or key in site.get("withdrawn", [])
            ):
                raise ValueError("VersionConflict")
            if op == "DELETE":
                site.remove(key)
            else:
                normalized = site.validate_change(key, body)
                if op == "INSERT":
                    if not site.put(key, normalized, original=body):
                        raise ValueError("VersionConflict")
                else:
                    site.document(key)
                    if (
                        site.execute(
                            "UPDATE spark_persona_core_source_record SET body=%s WHERE owner_id=%s AND id=%s",
                            (encode(normalized), site.owner, key),
                        ).rowcount
                        != 1
                    ):
                        raise LookupError("DocumentNotFound")
                    record(site, key, op, body, version)
                    site.changed()
            accepted += 1
    return {"accepted": accepted, "duplicates": len(items) - accepted}


def backfill(cur):
    """Install version-one baselines for stores created before the outbox."""
    import json

    from personainsight.repositories.db_driver import execute_values

    cur.execute("""SELECT d.owner_id,d.id,d.body FROM spark_persona_core_source_record d
        LEFT JOIN spark_persona_core_sync_source_state s ON s.owner_id=d.owner_id AND s.source_id=d.id
        WHERE s.source_id IS NULL""")
    rows = cur.fetchall()
    if not rows:
        return
    cur.execute("SELECT owner_id FROM spark_persona_core_sync_pending_user")
    pending = {r[0] for r in cur}
    execute_values(
        cur,
        """INSERT INTO spark_persona_core_sync_source_state(owner_id,source_id,source_version,synced_version)
        VALUES %s ON DUPLICATE KEY UPDATE NOTHING""",
        [(owner, key, 1, int(owner not in pending)) for owner, key, _ in rows],
    )
    execute_values(
        cur,
        """INSERT INTO spark_persona_core_source_change_log(owner_id,source_id,source_version,operation,checksum,confirmed_at)
        VALUES %s ON DUPLICATE KEY UPDATE NOTHING""",
        [
            (owner, key, 1, "INSERT", digest(json.loads(raw)), owner in pending)
            for owner, key, raw in rows
        ],
        template="(%s,%s,%s,%s,%s,CASE WHEN %s THEN NULL ELSE current_timestamp END)",
    )
    cur.execute(
        "SELECT owner_id,value FROM spark_persona_core_sync_user_state WHERE key='published'"
    )
    for owner, raw in cur.fetchall():
        published = json.loads(raw) or {}
        remember(cur, owner, published.get("memories", {}))


def remember(cur, owner, mapping):
    from personainsight.repositories.db_driver import execute_values

    execute_values(
        cur,
        """INSERT INTO spark_persona_core_memory_source_ref(owner_id,source_id,memory_id,knowledge_level)
        VALUES %s ON DUPLICATE KEY UPDATE NOTHING""",
        [
            (owner, ref, mid, c["kind"])
            for mid, c in mapping.items()
            for ref in c["refs"]
        ],
        page_size=500,
    )
