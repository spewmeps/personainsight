"""Per-request date boundaries shared by DataVec and BM25."""

from personainsight.providers.vector_store import window


def temporal_search(memory, query, filters, params, timing):
    if timing is None:
        return memory.search(query=query, filters=filters, **params)
    if "event_day" in filters and (timing.start or timing.end):
        raise ValueError("单日与日期范围不能同时使用")
    limit = params.get("top_k", 20)
    if not 1 <= limit <= 20:
        raise ValueError("时间检索 top_k 应为 1 到 20")
    # The SDK runs both search methods synchronously. Never share per-request
    # bounds through mutable attributes on the singleton vector store.
    token = window.set((timing.start, timing.end, timing.logic))
    try:
        if timing.rerank:
            params = {**params, "top_k": 2001}
        response = memory.search(query=query, filters=filters, **params)
    finally:
        window.reset(token)
    rows = response["results"]
    truncated = len(rows) > 2000
    if truncated:
        rows = rows[:2000]
    popularity = (
        memory.vector_store.popularity(filters, timing)
        if timing.sort_by == "popularity"
        else None
    )
    timing.rank(rows, popularity)
    if truncated:
        for row in rows[:limit]:
            row["temporal"]["candidate_limit"] = 2000
    response["results"] = rows[:limit]
    return response
