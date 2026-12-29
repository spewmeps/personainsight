"""Persistent, revision-checked statistics for registered extended users."""

import json
import logging
import os
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from itertools import batched, groupby
from threading import Event, Thread
from types import SimpleNamespace

from sqlalchemy.exc import TimeoutError as PoolTimeout

from personainsight.core.config import ACCOUNTS, TZ, digest, timestamp
from personainsight.engine.compute import snapshot_version
from personainsight.models.registry import CONFIG_VERSION
from personainsight.repositories.database import owner_id, transaction
from personainsight.repositories.db_driver import driver, execute_values
from personainsight.repositories.local import record_visible
from personainsight.services.user_summary import activity_row, sync_label

logger = logging.getLogger(__name__)
BATCH_SIZE = 16
PAGE_SIZE = 512

REGISTRY = """
    FROM spark_persona_core_sync_user_state i
    JOIN spark_persona_core_source_revision r ON r.owner_id=i.owner_id
    LEFT JOIN spark_persona_core_sync_user_state s ON s.owner_id=i.owner_id AND s.key='spark_keys'
    LEFT JOIN spark_persona_core_source_overview o ON o.owner_id=i.owner_id
        AND o.revision=r.revision AND o.instance=i.value AND o.config_id=%s
        AND (o.expires_at IS NULL OR o.expires_at>%s)
"""
SCOPE = " WHERE i.key='instance' AND i.owner_id LIKE %s"


def _config():
    return digest(
        [
            CONFIG_VERSION,
            *(
                os.getenv(key)
                for key in (
                    "DEMO_AS_OF",
                    "EMBEDDING_MODEL",
                    "VECTOR_DIMENSION",
                    "LLM_MODEL",
                )
            ),
        ]
    )


def _subject(tenant, uid, raw):
    instance = digest([tenant, "extended", uid, json.loads(raw)])
    return f"{uid}-extended-{instance[:16]}"


def _documents(cur, owners):
    last = ("", "")
    while True:
        cur.execute(
            """SELECT owner_id,id,body FROM spark_persona_core_source_record
            WHERE owner_id IN %s AND (owner_id,id)>(%s,%s)
            ORDER BY owner_id,id LIMIT %s""",
            (owners, *last, PAGE_SIZE),
        )
        page = cur.fetchall()
        yield from page
        if len(page) < PAGE_SIZE:
            break
        last = page[-1][:2]


def _sources(cur, owners):
    if not owners:
        return {}, iter(())
    cur.execute(
        """SELECT owner_id,min(created_at),max(event_no) FROM spark_persona_core_source_change_log
        WHERE owner_id IN %s GROUP BY owner_id""",
        (owners,),
    )
    logs = {owner: (first, mark) for owner, first, mark in cur}
    return logs, groupby(_documents(cur, owners), key=lambda record: record[0])


def _snapshot(tenant, item, state, logs, documents, now):
    owner, raw, revision, mark, joined, latest, name, w3id, department, days = item
    uid = owner.split(":", 1)[1]
    articles = state.get("spark_articles", {})
    fixed = os.getenv("DEMO_AS_OF") or state.get("clock")
    clock = timestamp(fixed) if fixed else now
    edges = {}
    expires = None
    if mark is None:
        revoked = set(state.get("revoked", []))
        first, mark = logs.get(owner, (None, 0))
        expires = first if first and first > now else None
        joined = first.astimezone(TZ).date() if first and first <= now else None
        latest = name = w3id = department = None
        active = set()
        for page in batched(documents, PAGE_SIZE):
            docs = {}
            for _, key, body in page:
                doc = json.loads(body)
                if not record_visible(uid, articles, revoked, key, doc):
                    continue
                docs[key] = doc
                for field in ("occurred_at", "valid_until"):
                    if value := doc.get(field):
                        at = timestamp(value)
                        if at > clock:
                            edges.setdefault(key, []).append(value)
                        if at > now and (expires is None or at < expires):
                            expires = at
            row, dates = activity_row(
                uid,
                docs,
                "profile:P01:v1",
                state.get("blocked", []),
                first,
                now,
                "pending",
            )
            active.update(dates)
            if "profile:P01:v1" in docs:
                name, w3id, department = row["name"], row["w3id"], row["department"]
            if row["last_active"] and (not latest or row["last_active"] > latest):
                latest = row["last_active"]
        days = ",".join(sorted(day.isoformat() for day in active))
    site = SimpleNamespace(
        subject=_subject(tenant, uid, raw), articles=articles, get=state.get
    )
    version = snapshot_version(site, mark, clock, edges)
    return (
        owner,
        raw,
        revision,
        _config(),
        now.date(),
        version,
        expires,
        mark,
        joined,
        latest,
        name,
        w3id,
        department,
        days,
    )


def _build_rows(cur, tenant, items, now):
    cur.execute(
        """SELECT owner_id,key,value FROM spark_persona_core_sync_user_state
        WHERE owner_id IN %s AND key IN ('blocked','revoked','withdrawn','clock','spark_articles')""",
        (tuple(item[0] for item in items),),
    )
    settings = defaultdict(dict)
    for owner, key, raw in cur:
        settings[owner][key] = raw
    missing = tuple(item[0] for item in items if item[3] is None)
    logs, groups = _sources(cur, missing)
    current, documents = next(groups, (None, ()))
    for item in items:
        owner, raw, revision = item[:3]
        try:
            state = {key: json.loads(value) for key, value in settings[owner].items()}
            yield _snapshot(
                tenant, item, state, logs, documents if owner == current else (), now
            )
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
            logger.warning(
                "用户统计数据异常 owner_hash=%s: %s",
                digest(owner)[:12],
                type(exc).__name__,
            )
            yield (
                owner,
                raw,
                revision,
                _config(),
                now.date(),
                "",
                now + timedelta(minutes=10),
                0,
                None,
                None,
                None,
                None,
                None,
                "",
            )
        if owner == current:
            current, documents = next(groups, (None, ()))


def refresh_batch(tenant, after=""):
    prefix = digest([tenant, "extended", None]) + ":"
    with transaction() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cur.execute("SELECT pg_try_advisory_xact_lock(2027,hashtext(%s))", (prefix,))
        if not cur.fetchone()[0]:
            return None
        now = datetime.now(TZ)
        cur.execute(
            """SELECT i.owner_id,i.value,r.revision,
                      CASE WHEN o.expires_at IS NULL AND o.version<>'' AND %s
                           AND NOT EXISTS (SELECT 1 FROM spark_persona_core_sync_user_state c
                               WHERE c.owner_id=i.owner_id AND c.key='clock' AND c.value<>'null')
                           THEN o.watermark END,o.joined_on,o.last_active,
                      o.display_name,o.w3id,o.department,o.active_days"""
            + REGISTRY
            + SCOPE
            + """ AND s.owner_id IS NOT NULL AND i.owner_id>%s
                AND (o.owner_id IS NULL OR o.version_day<>%s)
                ORDER BY i.owner_id LIMIT %s""",
            (
                not os.getenv("DEMO_AS_OF"),
                _config(),
                now,
                prefix + "%",
                after or prefix,
                now.date(),
                BATCH_SIZE,
            ),
        )
        items = cur.fetchall()
        if not items:
            return None
        rows = list(_build_rows(cur, tenant, items, now))
        execute_values(
            cur,
            """INSERT INTO spark_persona_core_source_overview
            (owner_id,instance,revision,config_id,version_day,version,expires_at,watermark,
             joined_on,last_active,display_name,w3id,department,active_days)
            VALUES %s ON DUPLICATE KEY UPDATE instance=excluded.instance,
            revision=excluded.revision,config_id=excluded.config_id,version_day=excluded.version_day,
            version=excluded.version,expires_at=excluded.expires_at,watermark=excluded.watermark,
            joined_on=excluded.joined_on,last_active=excluded.last_active,
            display_name=excluded.display_name,w3id=excluded.w3id,
            department=excluded.department,active_days=excluded.active_days""",
            rows,
        )
        return items[-1][0] if len(items) == BATCH_SIZE else None


def _run(stop):
    tenant = os.getenv("MEM0_TENANT", "demo")
    after = ""
    while not stop.is_set():
        try:
            after = refresh_batch(tenant, after)
            if after:
                continue
        except (driver().Error, PoolTimeout, OSError, RuntimeError, ValueError) as exc:
            logger.error("用户总览统计更新失败: %s", type(exc).__name__)
        stop.wait(5)


@asynccontextmanager
async def overview_lifespan(app):
    stop = Event()
    thread = Thread(target=_run, args=(stop,), daemon=True, name="user-overview")
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=2)


def overview_entries(tenant, demo_row):
    scope = digest([tenant, "extended", None])
    prefix = scope + ":"
    demos = {owner_id(scope, uid): name for name, uid in ACCOUNTS.items()}
    entries = []
    missing = 0
    invalid = 0
    with transaction() as cur:
        now = datetime.now(TZ)
        cur.execute(
            """SELECT i.owner_id,i.value,s.owner_id IS NOT NULL,o.version_day,
                o.joined_on,o.last_active,o.display_name,o.w3id,o.department,o.active_days,
                o.version,t.state,p.owner_id IS NOT NULL OR EXISTS (
                    SELECT 1 FROM spark_persona_core_source_change_log l
                    WHERE l.owner_id=i.owner_id AND l.confirmed_at IS NULL)"""
            + REGISTRY
            + """ LEFT JOIN spark_persona_core_sync_task t ON t.owner_id=i.owner_id AND t.version=o.version
                LEFT JOIN spark_persona_core_sync_pending_user p ON p.owner_id=i.owner_id"""
            + SCOPE,
            (_config(), now, prefix + "%"),
        )
        for (
            owner,
            raw,
            spark,
            day,
            joined,
            latest,
            name,
            w3id,
            department,
            days,
            version,
            task,
            pending,
        ) in cur:
            uid = owner[len(prefix) :]
            if not spark:
                if owner in demos:
                    match = (uid, demos[owner], "extended", _subject(tenant, uid, raw))
                    entries.append(demo_row(match, now))
                continue
            if day != now.date():
                missing += 1
                continue
            if not version:
                invalid += 1
                continue
            active = {date.fromisoformat(value) for value in days.split(",") if value}
            entries.append(
                (
                    {
                        "uid": uid,
                        "name": name,
                        "w3id": w3id,
                        "department": department,
                        "joined": joined,
                        "last_active": latest.astimezone(TZ) if latest else None,
                        "active": now.date() in active,
                        "sync": sync_label(task, pending),
                    },
                    active,
                )
            )
    return entries, now, missing, invalid
