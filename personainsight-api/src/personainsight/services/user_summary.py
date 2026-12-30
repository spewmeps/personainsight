"""Tenant user statistics for the extended dataset, by Shanghai calendar day."""

from datetime import timedelta

from personainsight.core.config import TZ, encode, timestamp
from personainsight.engine.lifecycle.policy import ACTIONS, category
from personainsight.engine.profiles import block_filter

BEHAVIORS = set(ACTIONS.values()) | {"搜索", "AI助手提问", "评论内容", "报名"}


def display_identity(identity):
    return {
        key: value.strip()
        for key in ("name", "w3id")
        if isinstance(value := identity.get(key), str) and value.strip()
    }


def user_row(site, now):
    docs = site.visible()
    status = site.sync_status(site.version(docs))
    sync = sync_label(status["state"], status["unconfirmed"])
    # The change log records ingestion, not the upstream registration time.
    first = site.execute(
        "SELECT min(created_at) FROM spark_persona_core_source_change_log WHERE owner_id=%s",
        (site.owner,),
    ).fetchone()[0]
    return activity_row(
        site.uid, docs, site.identity_id, site.get("blocked", []), first, now, sync
    )


def sync_label(state, unconfirmed):
    if state in ("failed", "retry_wait", "error"):
        return "failed"
    if state == "succeeded" and not unconfirmed:
        return "synced"
    return "pending"


def activity_row(uid, docs, identity_id, terms, first, now, sync):
    blocked = block_filter(terms)
    identity = docs.get(identity_id, {})
    if terms and blocked(encode(identity)):
        identity = {}
    display = display_identity(identity)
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
        if at > now or (terms and blocked(encode(doc))):
            continue
        if latest is None or at > latest:
            latest = at
        if (now.date() - at.date()).days < 30:
            active_days.add(at.date())
    return {
        "uid": uid,
        "name": display.get("name"),
        "w3id": display.get("w3id"),
        "department": identity.get("department"),
        "last_active": latest,
        "active": now.date() in active_days,
        "joined": first.astimezone(TZ).date() if first and first <= now else None,
        "sync": sync,
    }, active_days


def summarize(entries, now, *, scope="all", q="", page=1, page_size=10):
    daily = {}
    for offset in reversed(range(30)):
        day = now.date() - timedelta(days=offset)
        daily[day] = {"day": day, "active": 0, "added": 0}
    users = []
    counts = {"synced": 0, "pending": 0, "failed": 0}
    q = q.strip().casefold()
    for user, days in entries:
        for day in days:
            if day in daily:
                daily[day]["active"] += 1
        if user["joined"] in daily:
            daily[user["joined"]]["added"] += 1
        counts[user["sync"]] += 1
        if not (
            scope == "all"
            or scope == user["sync"]
            or (scope == "active" and user["active"])
            or (scope == "added" and user["joined"] == now.date())
        ):
            continue
        if q and q not in user["uid"]:
            label = " ".join(filter(None, (user["name"], user.get("w3id"))))
            if q not in label.casefold():
                continue
        users.append(user)
    users.sort(
        key=lambda u: (
            u["last_active"] is None,
            -(u["last_active"].timestamp() if u["last_active"] else 0),
            u["uid"],
        )
    )
    page = min(page, max(1, (len(users) + page_size - 1) // page_size))
    start = (page - 1) * page_size
    return {
        "as_of": now,
        "daily": list(daily.values()),
        "counts": counts,
        "total": sum(counts.values()),
        "filtered_total": len(users),
        "page": page,
        "users": users[start : start + page_size],
    }
