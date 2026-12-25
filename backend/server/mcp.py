"""Read-only tools shared by stdio and authenticated Streamable HTTP."""

import asyncio
import os
from contextlib import closing
from datetime import date

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from backend import retrieval
from backend.common.config import configure
from backend.retrieval import Filters
from backend.retrieval.options import Fields, Group, Periods, Sort, Weights
from backend.retrieval.temporal import Mode
from backend.sync.worker import Site


def create_server(site: Site | None) -> FastMCP:
    mcp = FastMCP(
        "PersonaInsight",
        log_level="WARNING",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[
                "localhost:*",
                "127.0.0.1:*",
                "backend:8000",
                *os.getenv("MCP_ALLOWED_HOSTS", "").split(),
            ],
            allowed_origins=os.getenv("MCP_ALLOWED_ORIGINS", "").split(),
        ),
    )

    def read(filters, **kwargs):
        if site is not None:
            return retrieval.retrieve(site, filters, **kwargs)
        from backend.server.public import principal

        try:
            bound = Site(*principal.get())
            with closing(bound.db), closing(bound.engine):
                return retrieval.retrieve(bound, filters, **kwargs)
        except Exception as exc:
            if (
                isinstance(exc, RuntimeError)
                and str(exc) == "画像未发布或已失效，请先同步"
            ):
                raise
            raise RuntimeError("查询失败，请检查参数、授权与发布状态") from None

    @mcp.tool()
    async def search_memories(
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
        return await asyncio.to_thread(
            read,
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

    @mcp.tool()
    async def query_user_data(
        filters: Filters,
        start: date | None = None,
        end: date | None = None,
        limit: int = 10,
        cursor: list[int | str] | None = None,
        group_by: Group | None = None,
        periods: Periods | None = None,
        fields: Fields | None = None,
        expand_sources: bool = False,
    ) -> dict:
        """按元数据精确查询、统计或分页列出记忆。fact 可用 group_by=day/week/topic，periods 比较多个左闭右开时间段，limit=0 只统计。filters 支持 OR、IN、NOT。fields 选择字段，expand_sources 展开来源。"""
        return await asyncio.to_thread(
            read,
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

    return mcp


def run():
    configure()
    site = Site(os.environ["SITE_USER"], os.environ["SITE_DATASET"])
    try:
        create_server(site).run(transport="stdio")
    finally:
        site.engine.close()
        site.db.close()
