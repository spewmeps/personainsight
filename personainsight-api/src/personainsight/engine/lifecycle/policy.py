"""Event-time eligibility for structured site records."""

from datetime import timedelta

from personainsight.core.config import timestamp
from personainsight.models.registry import BY_NAME

DAYS = {n: s.ttl_days for n, s in BY_NAME.items()}
HALF_LIFE = {n: s.half_life for n, s in BY_NAME.items() if s.half_life}
ACTIONS = {
    "view": "浏览内容",
    "favorite": "收藏内容",
    "unfavorite": "收藏内容",
    "like": "点赞内容",
    "share": "分享内容",
    "comment": "发布评论",
    "publish": "发布内容",
}
STATE_KEYS = {n: s.state_key for n, s in BY_NAME.items() if s.state_key}
ENDED = {
    "已完成",
    "通过验收",
    "已取消",
    "已关闭",
    "已退出",
    "已离任",
    "已结束",
    "取消关注",
    "取消订阅",
    "unfavorite",
    "unfollow",
    "unsubscribe",
    "completed",
    "cancelled",
    "closed",
}


def category(item):
    if item.get("activity_type") == "订阅品牌":
        return "订阅品牌/技术方向"
    return (
        item.get("activity_type")
        or ACTIONS.get(item.get("action"))
        or ("AI助手提问" if item.get("message_id") else None)
    )


def deadline(item):
    days = DAYS.get(category(item))
    limits = []
    if (
        days
        and item.get("occurred_at")
        and not (
            category(item) == "AI助手提问" and item.get("long_term_preference") is True
        )
    ):
        at = timestamp(item["occurred_at"])
        limits.append(
            at.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=days)
        )
    if item.get("valid_until"):
        limits.append(timestamp(item["valid_until"]))
    return min(limits, default=None)


def state_key(item):
    kind = category(item)
    if kind == "所在部门":
        return (kind, "current")
    ident = item.get("state_id") or item.get(STATE_KEYS.get(kind))
    return (kind, ident) if ident else None


def evaluate(docs, now):
    latest = {}
    result = {}
    for key, item in docs.items():
        at = timestamp(item["occurred_at"]) if item.get("occurred_at") else None
        if at and at > now:
            result[key] = "future"
            continue
        state = state_key(item)
        if state and at:
            latest[state] = max(latest.get(state, (at, key)), (at, key))
        end = deadline(item)
        if (
            item.get("active") is False
            or item.get("status") in ENDED
            or item.get("action") in ENDED
        ):
            result[key] = "ended"
        elif end and now >= end:
            result[key] = "review" if category(item) == "擅长领域" else "expired"
        else:
            result[key] = "active"
    for key, item in docs.items():
        state = state_key(item)
        if state in latest and result[key] == "active" and latest[state][1] != key:
            result[key] = "superseded"
    return result


def weight(item, now):
    half = HALF_LIFE.get(category(item))
    if not half:
        return 1.0
    age = (now.date() - timestamp(item["occurred_at"]).date()).days
    return 2 ** (-max(0, age) / half)
