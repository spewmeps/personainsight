"""Authenticated Mem0 reads. Only the publisher and governance checks see source data."""

import logging
from datetime import date, datetime, timedelta

from pydantic import TypeAdapter

from personainsight.core.config import TZ
from personainsight.engine.knowledge import restore
from personainsight.engine.retrieval.temporal import Mode, SearchTime
from personainsight.models.retrieval import (
    Fields,
    Filters,
    Group,
    Periods,
    Sort,
    Weights,
)

logger = logging.getLogger(__name__)


def record_retrieval(site):
    try:
        site.execute(
            """INSERT INTO spark_persona_core_memory_retrieval_daily(tenant,retrieval_day,calls)
               VALUES(%s,%s,1) ON DUPLICATE KEY UPDATE
               calls=spark_persona_core_memory_retrieval_daily.calls+1""",
            (site.tenant, datetime.now(TZ).date()),
        )
    except Exception:
        # A metrics failure must not discard a verified retrieval result.
        logger.exception("记忆检索计数失败")


def retrieve(
    site,
    filters,
    *,
    query=None,
    limit=5,
    start=None,
    end=None,
    cursor=None,
    temporal_mode: Mode = "semantic",
    half_life_days=None,
    time_weight=None,
    group_by: Group | None = None,
    periods: Periods | None = None,
    fields: Fields | None = None,
    expand_sources=False,
    min_score=0.0,
    behavior_weights: Weights | None = None,
    sort_by: Sort = "relevance",
):
    if not 0 <= limit <= 20 or query is not None and (not query.strip() or not limit):
        raise ValueError("无效查询或数量超限")
    if limit == 0 and filters.knowledge_level != "fact":
        raise ValueError("无效参数，只有 fact 统计可用 limit=0，获取正文请使用 1 至 20")
    if cursor and (
        len(cursor) != 2 or type(cursor[0]) is not int or not isinstance(cursor[1], str)
    ):
        raise ValueError("无效分页游标")
    if filters.event_date and (start or end):
        raise ValueError("无效参数，单日 event_date 与日期范围 start、end 不能同时使用")
    if filters.event_date:
        if filters.event_date == date.max:
            raise ValueError("无效日期")
        start, end = filters.event_date, filters.event_date + timedelta(days=1)
    if start and end and start >= end:
        raise ValueError("结束日期应晚于开始日期")
    if periods is not None:
        periods = TypeAdapter(Periods).validate_python(periods)
        if start or end:
            raise ValueError("无效参数，periods 与单日或起止日期互斥")
    if fields is not None:
        fields = TypeAdapter(Fields).validate_python(fields)
        if "sources" in fields and not expand_sources:
            raise ValueError("无效参数，请先开启 expand_sources")
    if group_by or periods:
        if query is not None or filters.knowledge_level != "fact":
            raise ValueError("无效参数，分组和时间段对比仅限 fact 精确查询")
        TypeAdapter(Group | None).validate_python(group_by)
    logic = filters.logic()
    extra = logic.model_dump(exclude_none=True)
    pub = site.manifest()
    terms = filters.terms()
    page = {}
    memory_id = getattr(filters, "memory_id", None)
    if memory_id is not None:
        if (
            query is not None
            or start
            or end
            or cursor
            or extra
            or group_by
            or periods
            or not limit
        ):
            raise ValueError("memory_id 仅支持精确查询和简单属性过滤")
        rows = []
        if memory_id in pub["memories"]:
            rows = site.engine.lookup([memory_id])
            if (
                len(rows) != 1
                or rows[0]["id"] != memory_id
                or rows[0]["user_id"] != site.subject
            ):
                raise RuntimeError("索引和已发布版本不一致")
            meta = rows[0].get("metadata") or {}
            if any(meta.get(k) != v for k, v in terms.items()):
                rows = []
        page = {"count": len(rows)}
        if filters.knowledge_level == "fact":
            page["articles"] = int(bool(rows and rows[0]["metadata"].get("article_id")))
    elif query is not None:
        timing = SearchTime(
            as_of=site.now.date(),
            start=start,
            end=end,
            temporal_mode=temporal_mode,
            half_life_days=half_life_days,
            time_weight=time_weight,
            logic=logic,
            min_score=min_score,
            behavior_weights=behavior_weights,
            sort_by=sort_by,
        )
        rows = site.engine.rows(query, limit=limit, search_time=timing, **terms)
    elif (
        filters.knowledge_level == "profile"
        and limit >= 4
        and not (start or end or cursor or extra)
        and terms.keys() <= {"knowledge_level", "status", "profile_type", "model_key"}
    ):
        key = terms.pop("model_key", None)
        rows = site.engine.rows(**terms)
        if key:
            rows = [r for r in rows if r["metadata"].get("model_key") == key]
        page = {"count": len(rows)}
        rows = rows[:limit]
    else:
        page = site.engine.page(
            terms,
            limit=limit,
            cursor=cursor,
            logic=extra,
            group_by=group_by,
            periods=[p.model_dump(mode="json") for p in periods] if periods else None,
            start=str(start) if start else None,
            end=str(end) if end else None,
        )
        rows = page.pop("results")
    docs = site.visible() if rows else {}
    result = []
    for row in rows:
        claim = pub["memories"].get(row["id"])
        if not claim:
            if query is not None:
                continue
            raise RuntimeError("未发布的索引记录")
        claim = restore(claim, row)
        m = row.get("metadata") or {}
        if row["user_id"] != site.subject or not set(claim["refs"]) <= docs.keys():
            raise RuntimeError("索引和已发布版本不一致")
        item = {k: claim[k] for k in ("kind", "field", "refs")}
        item.update(
            text=row["memory"],
            memory_id=row["id"],
            score=row.get("score"),
            quotes={
                k: docs[k]["content"] for k in claim["refs"] if k.startswith("chat:")
            },
        )
        if row.get("temporal"):
            item["temporal"] = row["temporal"]
        for k in ("evidence_start_at", "evidence_end_at"):
            if m.get(k):
                item[k] = m[k]
        if claim["kind"] == "fact":
            item.update(
                {
                    k: m[k]
                    for k in (
                        "document_id",
                        "occurred_at",
                        "source_type",
                        "article_id",
                        "title_at_event",
                        "status",
                    )
                    if k in m
                }
            )
        if fields:
            for key in (
                "source_name",
                "source_code",
                "topic",
                "model_key",
                "profile_type",
                "observation_direction",
                "status",
                "source_type",
            ):
                if key in m:
                    item[key] = m[key]
        if "popularity" in row:
            item["popularity"] = row["popularity"]
        if expand_sources:
            item["sources"] = {ref: docs[ref] for ref in claim["refs"]}
        if fields:
            item = {key: item[key] for key in fields if key in item}
        result.append(item)
    if site.manifest()["version"] != pub["version"]:
        raise RuntimeError("检索期间来源发生变化")
    record_retrieval(site)
    return {"items": result, **page, "version": pub["version"]}


def recall(site, query, knowledge_level=None, profile_type=None, *, limit=5):
    return retrieve(
        site,
        Filters(
            knowledge_level=knowledge_level, profile_type=profile_type, status="active"
        ),
        query=query or None,
        limit=limit,
    )
