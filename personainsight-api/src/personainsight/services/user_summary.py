"""Tenant user statistics for the extended dataset, by Shanghai calendar day."""

from datetime import timedelta

from personainsight.core.config import TZ, encode, timestamp
from personainsight.engine.lifecycle.policy import ACTIONS, category
from personainsight.engine.profiles import block_filter

BEHAVIORS = set(ACTIONS.values()) | {"搜索", "AI助手提问", "评论内容"}


def user_row(site, now):
    docs = site.visible()
    status = site.sync_status(site.version(docs))
    state = status["state"]
    if state in ("failed", "retry_wait", "error"):
        sync = "failed"
    elif state == "succeeded" and not status["unconfirmed"]:
        sync = "synced"
    else:
        sync = "pending"

    # The change log records ingestion, not the upstream registration time.
    first = site.execute(
        "SELECT min(created_at) FROM spark_persona_core_source_change_log WHERE owner_id=%s",
        (site.owner,),
    ).fetchone()[0]
    blocked = block_filter(site.get("blocked", []))
    identity = docs.get(site.identity_id, {})
    if blocked(encode(identity)):
        identity = {}
    latest = None
    active_days = set()
    for doc in docs.values():
        if category(doc) not in BEHAVIORS or not doc.get("occurred_at"):
            continue
        if category(doc) == "AI助手提问" and (
            not doc.get("consent") or doc.get("role") != "user"
        ):
            continue
        at = timestamp(doc["occurred_at"])
        if at > now or blocked(encode(doc)):
            continue
        if latest is None or at > latest:
            latest = at
        if (now.date() - at.date()).days < 30:
            active_days.add(at.date())
    return {
        "uid": site.uid,
        "name": identity.get("name"),
        "department": identity.get("department"),
        "last_active": latest,
        "active": now.date() in active_days,
        "joined": first.astimezone(TZ).date() if first and first <= now else None,
        "sync": sync,
    }, active_days


def summarize(entries, now):
    daily = {}
    for offset in reversed(range(30)):
        day = now.date() - timedelta(days=offset)
        daily[day] = {"day": day, "active": 0, "added": 0}
    users = []
    counts = {"synced": 0, "pending": 0, "failed": 0}
    for user, days in entries:
        for day in days:
            if day in daily:
                daily[day]["active"] += 1
        if user["joined"] in daily:
            daily[user["joined"]]["added"] += 1
        counts[user["sync"]] += 1
        users.append(user)
    users.sort(
        key=lambda u: (
            u["last_active"] is None,
            -(u["last_active"].timestamp() if u["last_active"] else 0),
            u["uid"],
        )
    )
    return {
        "as_of": now,
        "daily": list(daily.values()),
        "counts": counts,
        "users": users,
    }
