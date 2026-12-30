"""Stable business-day buckets shared by storage and source lookup."""

import re
from collections import defaultdict

from personainsight.core.config import timestamp

SHORT_NAMES = {"加入的会战/突击队": "突击队", "根技术领军/成员": "根技术成员"}
SUBJECTS = {
    "搜索": "query",
    "关注的学术领域": "subfield",
    "火花奖": "subject",
    "创新先锋": "subject",
    "接口专家领域": "domain",
    "擅长领域": "skill",
    "订阅品牌": "brand",
    "订阅品牌/技术方向": "brand",
    "报名": "activity",
    "加入的会战/突击队": "team",
    "技术要素Owner": "element",
    "难题揭榜": "challenge",
    "根技术领军/成员": "root",
    "技术货架负责人": "shelf",
    "所在部门": "department",
}


def daily_groups(docs):
    buckets = defaultdict(list)
    for key, row in docs.items():
        category = row.get("activity_type")
        if category:
            at = timestamp(row["occurred_at"])
            buckets[category, at.date()].append((at, key))
    for (category, day), entries in buckets.items():
        keys = [key for _, key in sorted(entries)]
        first = docs[keys[0]]
        subject = (
            first.get(SUBJECTS.get(category, "topic")) or first.get("topic") or "记录"
        )
        subject = re.sub(r"[^\w.-]+", "", subject)[:18] or "记录"
        if category == "AI助手提问" and len(keys) > 1:
            topics = dict.fromkeys(docs[k].get("topic", "提问") for k in keys)
            subject = re.sub(r"[^\w.-]+", "", "与".join(topics))[:20] or "提问"
        if len(keys) > 1:
            subject += f"等{len(keys)}条"
        name = f"{SHORT_NAMES.get(category, category)}_{subject}_{day.isoformat()}"
        yield name, keys


def group_index(docs):
    return {name: keys for name, keys in daily_groups(docs)}
