"""Construct fact claims with source metadata."""

from personainsight.core.config import timestamp
from personainsight.engine.lifecycle.policy import category
from personainsight.models.registry import BY_NAME


def document_claim(key, row, state):
    from personainsight.engine.lifecycle.policy import DAYS

    kind = category(row) or "基本信息"
    action = row.get("action") or kind
    meta = {
        "record_type": "document",
        "source_name": kind,
        "source_type": action,
        "document_id": key,
        "status": state,
    }
    if kind in DAYS:
        meta["source_code"] = f"{BY_NAME[kind].id:02d}"
    if row.get("occurred_at"):
        at = timestamp(row["occurred_at"])
        meta.update(
            event_date=at.date().isoformat(),
            event_day=int(at.strftime("%Y%m%d")),
            occurred_at=at.isoformat(),
            event_ms=int(at.timestamp() * 1000),
        )
    for field in ("article_id", "title_at_event", "topic"):
        if row.get(field):
            meta[field] = row[field]
    # Embed the event itself, never a guessed summary of the article.
    skip = {
        "event_id",
        "record_id",
        "message_id",
        "session_id",
        "activity_type",
        "occurred_at",
        "action",
        "article_id",
        "consent",
    }
    detail = "，".join(
        f"{k}={v}" for k, v in row.items() if k not in skip and v is not None
    )
    text = f"{kind} {action if action != kind else ''} {meta.get('occurred_at', '')} {detail}".strip()
    return {
        "kind": "fact",
        "field": kind,
        "text": text,
        "refs": [key],
        "document": meta,
    }
