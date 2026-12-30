"""Source contract shared by the one-time importer and the worker."""

from personainsight.core.config import digest, encode
from personainsight.core.resources import SPARK_SCHEMA
from personainsight.models.registry import SOURCES

PROFILE = f'"{SPARK_SCHEMA}".spark_ai_assistant_user_portrait'
FEED = PROFILE + "_feed"

TYPES = {s.name: s.feed_type for s in SOURCES.values() if s.feed_type}
KINDS = {}
for name, kind in TYPES.items():
    KINDS.setdefault(kind, name)


def snapshot(kind, row):
    # Never copy an article body, even if the upstream supplied one.
    skip = {"body", "article_content", "article_body", "full_text"}
    if kind in (1, 3, 4, 5, 6):
        skip.add("content")
    return {k: v for k, v in row.items() if k not in skip}


def split(source):
    uid = int(source["user_id"])
    portrait = {k: v for k, v in source.items() if k not in ("categories", "user_id")}
    feeds = []
    for category, rows in source["categories"].items():
        if category not in TYPES:
            portrait[category] = rows
            continue
        for row in rows:
            kind = TYPES[category]
            key = row["record_id"]
            entity = (
                row.get("article_id")
                or row.get("post_id")
                or row.get("dossier_id")
                or row.get("task_id")
                or row.get("uni_entity_id")
            )
            # Reserve negative IDs for demo imports. Upstream IDs are independent.
            fid = -1 - int(digest([uid, category, key])[:15], 16)
            feeds.append(
                (
                    fid,
                    uid,
                    kind,
                    entity,
                    key,
                    dict(snapshot(kind, row), activity_type=category),
                )
            )
    return portrait, feeds


FIELDS = {
    1: ("title_at_event", "excerpt"),
    2: ("post_title", "title_at_event", "content"),
    3: ("title_at_event",),
    4: ("title_at_event",),
    5: ("title", "summary"),
    6: ("title_at_event",),
    7: ("subject", "challenge", "plan", "detail", "participation", "outcome"),
    8: ("challenge", "plan"),
    9: ("root", "activity", "contribution", "role"),
    10: ("shelf", "asset", "maintainer"),
    11: ("subject", "detail", "participation", "outcome"),
}


def context(kind, row):
    # The importer controls this envelope. Keep the full safe snapshot, including
    # author, column, topic tags and role fields lost in the legacy title｜excerpt.
    return encode({"persona_snapshot_v1": snapshot(kind, row)})
