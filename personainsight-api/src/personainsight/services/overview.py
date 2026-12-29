"""Batch read model for registered extended users."""

import json
import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from itertools import batched
from threading import Lock
from time import monotonic
from types import SimpleNamespace

from personainsight.core.config import ACCOUNTS, TZ, digest, timestamp
from personainsight.engine.compute import snapshot_version
from personainsight.repositories.database import owner_id, transaction
from personainsight.repositories.local import record_visible
from personainsight.services.user_summary import activity_row, sync_label


@dataclass
class Snapshot:
    token: tuple
    expires: datetime | None
    version: str
    row: dict
    days: set


# Keep only compact statistics for the current registry. Never cache source bodies.
_cache: dict[str, Snapshot] = {}
_lock = Lock()


def _load(cur, batch, tokens, now):
    cur.execute(
        """SELECT owner_id,key,value FROM spark_persona_core_sync_user_state
        WHERE owner_id IN %s AND key IN ('blocked','revoked','withdrawn','clock','spark_articles')""",
        (batch,),
    )
    settings = defaultdict(dict)
    for owner, key, raw in cur:
        settings[owner][key] = json.loads(raw)
    cur.execute(
        """SELECT owner_id,min(created_at),max(event_no) FROM spark_persona_core_source_change_log
        WHERE owner_id IN %s GROUP BY owner_id""",
        (batch,),
    )
    logs = {owner: (first, mark) for owner, first, mark in cur}
    cur.execute(
        """SELECT owner_id,id,body FROM spark_persona_core_source_record
        WHERE owner_id IN %s""",
        (batch,),
    )
    documents = defaultdict(dict)
    for owner, key, raw in cur:
        documents[owner][key] = json.loads(raw)

    for owner in batch:
        subject = tokens[owner][0]
        uid = owner.split(":", 1)[1]
        state = settings[owner]
        articles = state.get("spark_articles", {})
        revoked = set(state.get("revoked", []))
        docs = {
            k: v
            for k, v in documents.pop(owner, {}).items()
            if record_visible(uid, articles, revoked, k, v)
        }
        first, mark = logs.get(owner, (None, 0))
        fixed = os.getenv("DEMO_AS_OF") or state.get("clock")
        clock = timestamp(fixed) if fixed else now
        edges = {}
        expires = first if first and first > now else None
        for key, doc in docs.items():
            for field in ("occurred_at", "valid_until"):
                if value := doc.get(field):
                    at = timestamp(value)
                    if at > clock:
                        edges.setdefault(key, []).append(value)
                    if at > now and (expires is None or at < expires):
                        expires = at
        site = SimpleNamespace(subject=subject, articles=articles, get=state.get)
        version = snapshot_version(site, mark, clock, edges)
        row, days = activity_row(
            uid, docs, "profile:P01:v1", state.get("blocked", []), first, now, "pending"
        )
        yield owner, Snapshot(tokens[owner], expires, version, row, days)


def overview_entries(tenant, demo_row):
    if not _lock.acquire(timeout=1):
        return None
    try:
        return _read_entries(tenant, demo_row)
    finally:
        _lock.release()


def _read_entries(tenant, demo_row):
    global _cache
    scope = digest([tenant, "extended", None])
    prefix = scope + ":"
    demos = {owner_id(scope, uid): name for name, uid in ACCOUNTS.items()}
    entries = []
    deadline = monotonic() + 5
    with transaction() as cur:
        # Read revisions, visibility rules and task state from one snapshot.
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        now = datetime.now(TZ)
        cur.execute(
            """SELECT i.owner_id,i.value,r.revision,p.owner_id IS NOT NULL,
                EXISTS (SELECT 1 FROM spark_persona_core_source_change_log l
                        WHERE l.owner_id=i.owner_id AND l.confirmed_at IS NULL),
                s.owner_id IS NOT NULL
            FROM spark_persona_core_sync_user_state i
            JOIN spark_persona_core_source_revision r ON r.owner_id=i.owner_id
            LEFT JOIN spark_persona_core_sync_user_state s ON s.owner_id=i.owner_id AND s.key='spark_keys'
            LEFT JOIN spark_persona_core_sync_pending_user p ON p.owner_id=i.owner_id
            WHERE i.key='instance' AND i.owner_id LIKE %s""",
            (prefix + "%",),
        )
        tokens, pending, snapshots, missing = {}, set(), {}, []
        for owner, raw, revision, queued, unconfirmed, spark in cur:
            if not spark and owner not in demos:
                continue
            uid = owner[len(prefix) :]
            instance = digest([tenant, "extended", uid, json.loads(raw)])
            subject = f"{uid}-extended-{instance[:16]}"
            if not spark:
                entries.append(demo_row((uid, demos[owner], "extended", subject), now))
                continue
            tokens[owner] = (subject, revision, now.date())
            if queued or unconfirmed:
                pending.add(owner)
            cached = _cache.get(owner)
            if (
                cached
                and cached.token == tokens[owner]
                and (not cached.expires or now < cached.expires)
            ):
                snapshots[owner] = cached
            else:
                missing.append(owner)
        # Bound cold-start work per request. On retry every cached revision is
        # checked again before returning counts, including visibility changes.
        for batch in batched(missing, 64):
            snapshots.update(_load(cur, batch, tokens, now))
            if len(snapshots) < len(tokens) and monotonic() >= deadline:
                _cache = snapshots
                return None
        # Tasks may finish without changing the source revision.
        for batch in batched(snapshots, 256):
            cur.execute(
                """SELECT owner_id,state FROM spark_persona_core_sync_task
                WHERE (owner_id,version) IN %s""",
                (tuple((owner, snapshots[owner].version) for owner in batch),),
            )
            states = {owner: state for owner, state in cur}
            for owner in batch:
                snapshot = snapshots[owner]
                sync = sync_label(states.get(owner), owner in pending)
                entries.append((dict(snapshot.row, sync=sync), snapshot.days))
        _cache = snapshots
    return entries, now
