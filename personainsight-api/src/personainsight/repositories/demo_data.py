"""Batched fixture writes and reversible, owner-scoped fixture withdrawals."""

import json
from itertools import batched
from uuid import uuid4

from personainsight.core.config import DEMO_DATASETS, digest, encode
from personainsight.engine.ingestion import activity_records
from personainsight.repositories.database import transaction
from personainsight.repositories.db_driver import execute_values

PAGE = 100


def records(store, source, extended):
    yield "profile:P01:v1", source["identity"]
    for i, target in enumerate(source.get("follows", []), 1):
        yield f"relation:R{i:02}:v1", {"target": target, "active": True}
    if extended:
        yield from activity_records(store, source["categories"])
    else:
        for item in source.get("events", []):
            yield "event:" + item["event_id"], item
        for item in source.get("messages", []):
            if item["consent"] and item["role"] == "user":
                yield store.chat_id(item), item


def _log(cur, owner, rows, operation):
    execute_values(
        cur,
        """INSERT INTO spark_persona_core_source_change_log
        (owner_id,source_id,source_version,operation,checksum) VALUES %s""",
        [(owner, key, v, operation, checksum) for key, v, checksum in rows],
    )
    execute_values(
        cur,
        """INSERT INTO spark_persona_core_sync_source_state
        (owner_id,source_id,source_version,deleted) VALUES %s ON DUPLICATE KEY UPDATE
        source_version=excluded.source_version,deleted=excluded.deleted""",
        [(owner, key, v, operation == "DELETE") for key, v, _ in rows],
    )


def seed(store, source, extended, restore, report):
    # Check again after taking the source revision lock. A concurrent command
    # or Spark worker may have initialized this owner while we read the file.
    instance = store.get("instance")
    if (instance and not instance.startswith("demo_")) or store.get(
        "spark_articles"
    ) is not None:
        raise ValueError("当前用户已由业务来源管理，停止示例注入")
    removed = store.get("demo_removed", {}) if restore else {}
    if instance and not removed and (not extended or store.get("activity_imported")):
        report("用户已初始化，无需重复注入")
        return 0
    if not instance:
        store.set("instance", "demo_" + uuid4().hex)
    manifest = store.get("demo_seed", {})
    withdrawn = set(store.get("withdrawn", []))
    inputs = list(records(store, source, extended))
    if len(dict(inputs)) != len(inputs):
        raise ValueError("示例数据存在重复编号")
    total = len(inputs)
    report(f"读取到 {total} 条示例记录，每批 {PAGE} 条")
    inserted = processed = 0
    restored = set()
    with store.db.cursor() as cur:
        for page in batched(inputs, PAGE):
            ids = tuple(k for k, _ in page)
            cur.execute(
                "SELECT id,body FROM spark_persona_core_source_record WHERE owner_id=%s AND id IN %s",
                (store.owner, ids),
            )
            existing = dict(cur.fetchall())
            cur.execute(
                "SELECT source_id,source_version,deleted FROM spark_persona_core_sync_source_state WHERE owner_id=%s AND source_id IN %s",
                (store.owner, ids),
            )
            versions = {k: (v, d) for k, v, d in cur}
            values, events = [], []
            for key, item in page:
                if key in existing:
                    if not instance and json.loads(existing[key]) != item:
                        raise ValueError("已有不同内容的同名记录，取消注入")
                    continue
                version = 1
                if key in removed and versions.get(key) == (removed[key], True):
                    version = removed[key] + 1
                    restored.add(key)
                elif key in withdrawn or key in versions:
                    continue
                checksum = digest(item)
                manifest[key] = [version, checksum]
                values.append((store.owner, key, encode(item)))
                events.append((key, version, checksum))
            if values:
                execute_values(
                    cur,
                    "INSERT INTO spark_persona_core_source_record(owner_id,id,body) VALUES %s",
                    values,
                )
                _log(cur, store.owner, events, "INSERT")
            processed += len(page)
            inserted += len(values)
            report(
                f"注入进度 {processed}/{total}，新增 {inserted}，跳过 {processed - inserted}（待提交）"
            )
    if restored:
        store.set("withdrawn", sorted(withdrawn - restored))
        store.set("cleaned", sorted(set(store.get("cleaned", [])) - restored))
        store.set(
            "demo_removed", {k: v for k, v in removed.items() if k not in restored}
        )
    if not instance or inserted:
        store.execute(
            """INSERT INTO spark_persona_core_sync_user_state(owner_id,key,value)
            VALUES(%s,'demo_seed',%s) ON DUPLICATE KEY UPDATE value=excluded.value""",
            (store.owner, encode(manifest)),
        )
    if inserted:
        store.changed(count=inserted)
    if extended and not store.get("activity_imported"):
        store.set("activity_imported", True)
    return inserted


def _legacy_manifest(uid, extended):
    # Old Demo builds have no manifest. Only consider exact version-one matches.
    from personainsight.repositories.local import LocalStore

    path = DEMO_DATASETS / "user_data" / f"{uid}.json"
    if uid == "100001" and not extended:
        path = DEMO_DATASETS / "fixtures/100001_baseline.json"
    source = json.loads(path.read_text(encoding="utf-8"))
    return {k: [1, digest(v)] for k, v in records(LocalStore, source, extended)}


def remove(owner, uid, extended, confirm, report):
    """Do not construct Site here: doing so could seed the data being removed."""
    with transaction() as cur:
        cur.execute("SELECT current_database(),current_schema()")
        db, schema = cur.fetchone()
        report(f"数据库={db} 模式={schema} 用户={uid}")
        required = {
            "spark_persona_core_" + suffix
            for suffix in (
                "source_revision",
                "source_record",
                "source_change_log",
                "sync_source_state",
                "sync_user_state",
                "sync_pending_user",
            )
        }
        cur.execute("SELECT tablename FROM pg_tables WHERE schemaname=current_schema()")
        present = {name for (name,) in cur}
        if not required.intersection(present):
            return 0
        if missing := required - present:
            raise RuntimeError("当前模式缺表，停止删除：" + ", ".join(sorted(missing)))
        cur.execute(
            "SELECT revision FROM spark_persona_core_source_revision WHERE owner_id=%s FOR UPDATE",
            (owner,),
        )
        if not cur.fetchone():
            return 0
        cur.execute(
            """SELECT key,value FROM spark_persona_core_sync_user_state WHERE owner_id=%s AND key IN
            ('instance','spark_articles','spark_keys','demo_seed','demo_removed','withdrawn')""",
            (owner,),
        )
        state = {k: json.loads(value) for k, value in cur}
        if (
            not str(state.get("instance", "")).startswith("demo_")
            or "spark_articles" in state
            or "spark_keys" in state
        ):
            raise ValueError("无法确认是独立示例用户，拒绝删除")
        manifest = state.get("demo_seed")
        if manifest is None:
            report("旧版示例，按原始样本、版本及内容校验")
            manifest = _legacy_manifest(uid, extended)
        if not manifest:
            return 0
        cur.execute(
            """SELECT d.id,d.body,s.source_version FROM spark_persona_core_source_record d
            JOIN spark_persona_core_sync_source_state s ON s.owner_id=d.owner_id AND s.source_id=d.id
            WHERE d.owner_id=%s AND NOT s.deleted"""
            + (" FOR UPDATE" if confirm else ""),
            (owner,),
        )
        matches = {
            key: v + 1
            for key, body, v in cur
            if key in manifest and manifest[key] == [v, digest(json.loads(body))]
        }
        report(
            f"匹配 {len(matches)} 条，跳过已变更或不存在的记录 {len(manifest) - len(matches)} 条"
        )
        if not confirm or not matches:
            return len(matches)
        deleted = 0
        for page in batched(matches, PAGE):
            cur.execute(
                "DELETE FROM spark_persona_core_source_record WHERE owner_id=%s AND id IN %s",
                (owner, page),
            )
            if cur.rowcount != len(page):
                raise RuntimeError("示例记录已发生变化，删除已回滚")
            _log(cur, owner, [(k, matches[k], digest(None)) for k in page], "DELETE")
            deleted += len(page)
            report(f"删除进度 {deleted}/{len(matches)}（待提交）")
        updated = {
            "demo_seed": {k: v for k, v in manifest.items() if k not in matches},
            "demo_removed": {**state.get("demo_removed", {}), **matches},
            "withdrawn": sorted(set(state.get("withdrawn", [])).union(matches)),
        }
        execute_values(
            cur,
            """INSERT INTO spark_persona_core_sync_user_state(owner_id,key,value)
            VALUES %s ON DUPLICATE KEY UPDATE value=excluded.value""",
            [(owner, k, encode(v)) for k, v in updated.items()],
        )
        cur.execute(
            "UPDATE spark_persona_core_source_revision SET revision=revision+%s WHERE owner_id=%s",
            (len(matches), owner),
        )
        cur.execute(
            """INSERT INTO spark_persona_core_sync_pending_user(owner_id,changed_at,priority)
            VALUES(%s,clock_timestamp() AT TIME ZONE 'UTC',0)
            ON DUPLICATE KEY UPDATE changed_at=excluded.changed_at,priority=0""",
            (owner,),
        )
    return len(matches)
