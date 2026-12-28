from datetime import date

from personainsight.engine import retrieval
from personainsight.engine.retrieval import Filters
from personainsight.engine.retrieval.temporal import Mode
from personainsight.models.retrieval import (
    Fields,
    Group,
    Periods,
    QueryFilters,
    Sort,
    Weights,
)


def search_memories(
    site,
    query: str,
    filters: Filters,
    top_k: int = 5,
    start: date | None = None,
    end: date | None = None,
    temporal_mode: Mode = "semantic",
    half_life_days: int | None = None,
    time_weight: float | None = None,
    min_score: float = 0,
    behavior_weights: Weights | None = None,
    sort_by: Sort = "relevance",
    fields: Fields | None = None,
    expand_sources: bool = False,
) -> dict:
    """min_score 过滤原始分数，behavior_weights 按行为加权，popularity 按本人文章互动次数排序。fields 选择字段，expand_sources 展开来源。按语义和可选时间范围检索。semantic 原排序，balanced 综合，recent 近期优先。"""
    return retrieval.retrieve(
        site,
        filters,
        query=query,
        limit=top_k,
        start=start,
        end=end,
        temporal_mode=temporal_mode,
        half_life_days=half_life_days,
        time_weight=time_weight,
        min_score=min_score,
        behavior_weights=behavior_weights,
        sort_by=sort_by,
        fields=fields,
        expand_sources=expand_sources,
    )


def query_user_data(
    site,
    filters: QueryFilters,
    start: date | None = None,
    end: date | None = None,
    limit: int = 10,
    cursor: list[int | str] | None = None,
    group_by: Group | None = None,
    periods: Periods | None = None,
    fields: Fields | None = None,
    expand_sources: bool = False,
) -> dict:
    """filters.memory_id 精确读取当前用户已发布的单条记录，支持字段投影和来源展开。也可按元数据查询、统计或分页。fact 可用 group_by=day/week/topic，periods 比较多个左闭右开时间段，limit=0 只统计。filters 支持 OR、IN、NOT。fields 选择字段，expand_sources 展开来源。"""
    return retrieval.retrieve(
        site,
        filters,
        start=start,
        end=end,
        limit=limit,
        cursor=cursor,
        group_by=group_by,
        periods=periods,
        fields=fields,
        expand_sources=expand_sources,
    )


def search_facts(site, query: str, limit: int = 5) -> dict:
    """根据语义查询已发布的事实及其证据。"""
    return retrieval.retrieve(
        site, Filters(knowledge_level="fact"), query=query, limit=limit
    )


def get_recent_activities(site, days: int = 7, limit: int = 10) -> dict:
    """查询最近几个自然日内的事实，含今天。"""
    from datetime import timedelta

    if not 1 <= days <= 365:
        raise ValueError
    end = site.now.date() + timedelta(days=1)
    return retrieval.retrieve(
        site,
        Filters(knowledge_level="fact"),
        start=end - timedelta(days=days),
        end=end,
        limit=limit,
    )


def get_context(site, query: str, limit: int = 5) -> dict:
    """返回同一发布版本的画像和相关有效记忆。"""
    result = retrieval.retrieve(
        site, Filters(status="active"), query=query, limit=limit
    )
    result["profile"] = site.profiles()
    if result["version"] != site.manifest()["version"]:
        raise RuntimeError
    return result
