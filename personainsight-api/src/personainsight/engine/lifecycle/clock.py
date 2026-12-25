"""Wall-clock for services and a deterministic replay clock for fixtures."""

from datetime import datetime

from personainsight.core.config import TZ, timestamp


def clock_token(docs, now):
    # Crossing midnight or an intra-day boundary invalidates the snapshot.
    boundaries = sorted(
        (key, field)
        for key, item in docs.items()
        for field in ("occurred_at", "valid_until")
        if item.get(field) and timestamp(item[field]) > now
    )
    return [now.date().isoformat(), boundaries]


def current_time():
    return datetime.now(TZ)
