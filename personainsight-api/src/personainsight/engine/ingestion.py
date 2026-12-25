"""Map the extended fixture to site records without changing the small baseline."""

from personainsight.engine.lifecycle.policy import category as activity_category

ACTIONS = {
    "浏览内容": "view",
    "收藏内容": "favorite",
    "点赞内容": "like",
    "发布评论": "comment",
    "分享内容": "share",
}


def activity_articles(groups, uid):
    return {
        row["article_id"]: {
            "article_id": row["article_id"],
            "title": row["title_at_event"],
            "body": row["excerpt"],
            "topics": [row["field"], row["topic"]],
            "format": "overview"
            if row["format"] in ("原理解析", "技术综述")
            else "case",
            "readers": [uid],
        }
        for row in groups["浏览内容"]
    }


def activity_records(store, groups):
    for category, rows in groups.items():
        for row in rows:
            item = dict(row, activity_type=category)
            if category in ACTIONS:
                item.update(event_id=row["record_id"], action=ACTIONS[category])
                key = "event:" + row["record_id"]
            elif category == "AI助手提问":
                if not row["consent"] or row["role"] != "user":
                    continue
                key = store.chat_id(row)
            else:
                key = "activity:" + row["record_id"]
            yield key, item


def import_activity(store, groups):
    withdrawn = set(store.get("withdrawn", []))
    for key, item in activity_records(store, groups):
        if key not in withdrawn:
            store.put(key, item)


def normalize_activity(store, key, item):
    """Use the same business dimensions for appended events and imported records."""
    if "activity_type" in item:
        return item
    if key.startswith("event:"):
        article = store.articles[item["article_id"]]
        return dict(
            item,
            activity_type=activity_category(item),
            record_id=item["event_id"],
            topic=article["topics"][-1],
        )
    if key.startswith("chat:"):
        return dict(
            item,
            activity_type="AI助手提问",
            record_id=f"{item['session_id']}-{item['message_id']}",
            topic="推荐偏好"
            if item.get("long_term_preference")
            else item["content"][:16],
        )
    return item
