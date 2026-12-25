"""Exercise the live MCP tools against published rows, without invoking a chat model."""

import asyncio
import json
import os
import sys
from collections import Counter
from datetime import date, timedelta
from math import isclose

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from personainsight.core.config import ROOT, configure
from personainsight.services.site import Site

from example.agent.context import ContextAgent, Selection
from example.agent.runtime import Run


async def check(site, session):
    async def call(tool="query_user_data", **args):
        reply = await session.call_tool(tool, args)
        assert not reply.isError, reply.content[0].text[:150]
        return reply.structuredContent or json.loads(reply.content[0].text)

    views = {"knowledge_level": "fact", "source_type": "view"}
    # Reference values come from the full verified export, independently of GROUP BY.
    facts = [
        c["metadata"]
        for c in site.publication()["memories"].values()
        if c["kind"] == "fact"
    ]
    lo, hi = date(2026, 9, 22), date(2026, 12, 22)
    window = {"start": lo.isoformat(), "end": hi.isoformat()}
    viewed = [
        r
        for r in facts
        if r["source_type"] == "view"
        and window["start"] <= r["event_date"] < window["end"]
    ]

    def compare(actual, expected):
        assert actual["count"] == len(expected)
        assert actual["articles"] == len(
            {r["article_id"] for r in expected if r.get("article_id")}
        )

    run = Run(session, site, "每周浏览了几篇？", 3, "site", None)
    agent = ContextAgent(run)
    agent.preference_only = agent.profile_only = False
    tools = {tool.name: tool for tool in agent.tools}
    assert set(tools) <= {tool.name for tool in (await session.list_tools()).tools}
    page = await tools["query_user_data"].ainvoke(
        {"filters": views, "group_by": "week", "limit": 0, **window}
    )
    ctx = agent.assemble(
        Selection(
            task="周统计",
            selected=[page[0]["key"]],
            web_terms=[],
            complete=True,
            missing=[],
        )
    )
    assert len(run.trace) == 1
    stats = ctx["statistics"][0]
    assert stats["events"] == len(viewed)
    assert stats["distinct_articles"] == len({r["article_id"] for r in viewed})
    groups = stats["groups"]
    assert len(groups) == 14 and groups[0]["from_inclusive"] == window["start"]
    assert groups[-1]["through_inclusive"] == (hi - timedelta(days=1)).isoformat()
    for g in groups:
        assert date.fromisoformat(g["key"]).weekday() == 0
        compare(
            g,
            [
                r
                for r in viewed
                if g["from_inclusive"] <= r["event_date"] <= g["through_inclusive"]
            ],
        )
    print(
        "PASS one agent tool call, weeks / events / articles",
        len(groups),
        stats["events"],
        stats["distinct_articles"],
    )

    periods = [
        window,
        {"start": "2026-12-01", "end": "2026-12-22"},
        {"start": "2099-01-01", "end": "2099-01-03"},
    ]
    report = await call(filters=views, periods=periods, group_by="day", limit=0)
    compare(report, viewed)
    for period in report["periods"]:
        rows = [r for r in viewed if period["start"] <= r["event_date"] < period["end"]]
        compare(period, rows)
        assert (
            len(period["groups"])
            == (
                date.fromisoformat(period["end"]) - date.fromisoformat(period["start"])
            ).days
        )
        for g in period["groups"]:
            compare(g, [r for r in rows if r["event_date"] == g["key"]])
    assert not report["items"] and not report["cursor"]
    empty = await call(
        filters=views, start="2099-01-01", end="2099-01-15", group_by="week", limit=0
    )
    assert len(empty["groups"]) == 3 and all(
        g["count"] == g["articles"] == 0 for g in empty["groups"]
    )
    totals = await call(filters=views, periods=periods, limit=0)
    assert totals["periods"] == [
        {k: v for k, v in p.items() if k != "groups"} for p in report["periods"]
    ]
    print("PASS overlapping periods, distinct counts, zero days and weeks")

    filters = {
        "knowledge_level": "fact",
        "IN": {"source_type": ["view", "favorite", "like"]},
        "OR": [{"source_type": "view"}, {"source_type": "favorite"}],
        "NOT": {"article_id": "A06"},
    }
    expected = [
        r
        for r in facts
        if r.get("source_type") in ("view", "favorite") and r.get("article_id") != "A06"
    ]
    request = {
        "filters": filters,
        "group_by": "topic",
        "fields": ["document_id", "sources"],
        "expand_sources": True,
        "limit": 3,
    }
    first = await call(**request)
    compare(first, expected)
    assert {g["key"] for g in first["groups"]} == {r.get("topic") for r in expected}
    for g in first["groups"]:
        compare(g, [r for r in expected if r.get("topic") == g["key"]])
    second = await call(**request, cursor=first["cursor"])
    assert first["groups"] == second["groups"]
    docs = site.visible()
    assert len({r["document_id"] for r in first["items"] + second["items"]}) == 6
    for row in first["items"] + second["items"]:
        assert set(row) == {"document_id", "sources"}
        key = row["document_id"]
        assert row["sources"] == {key: docs[key]}
    print("PASS OR/IN/NOT, topic groups, paged projections and verified sources")

    for invalid in (
        {"filters": {"OR": [{"user_id": "other"}]}},
        {"filters": {"IN": {"user_id": ["other"]}}},
        {"filters": {"NOT": {}}},
        {"filters": views, "periods": periods, **window},
        {"filters": views, "fields": ["sources"]},
        {"filters": {"knowledge_level": "profile"}, "group_by": "day"},
    ):
        assert (await session.call_tool("query_user_data", invalid)).isError
    agent.profile_only = True
    try:
        await tools["query_user_data"].ainvoke(
            {"filters": {"knowledge_level": "profile"}, "expand_sources": True}
        )
    except ValueError:
        pass
    else:
        raise AssertionError("profile-only context exposed sources")
    print("PASS user isolation, protected profile context and parameter validation")

    search = {
        "filters": filters,
        "query": "数据库系统",
        "top_k": 10,
        "behavior_weights": {"favorite": 2},
        "sort_by": "popularity",
        "min_score": 0.1,
        "fields": [
            "score",
            "temporal",
            "popularity",
            "article_id",
            "source_type",
            "refs",
            "sources",
        ],
        "expand_sources": True,
    }
    hits = (await call("search_memories", **search))["items"]
    frequency = Counter(r["article_id"] for r in expected)
    assert hits
    ordering = [(r["popularity"], r["score"]) for r in hits]
    assert ordering == sorted(ordering, reverse=True)
    for hit in hits:
        assert hit["article_id"] != "A06" and hit["source_type"] in ("view", "favorite")
        assert hit["popularity"] == frequency[hit["article_id"]]
        t = hit["temporal"]
        assert t["base_score"] >= 0.1
        assert isclose(
            hit["score"],
            t["base_score"] * (2 if hit["source_type"] == "favorite" else 1),
        )
        assert hit["sources"] == {k: docs[k] for k in hit["refs"]}
    strict = await call("search_memories", **{**search, "min_score": 1.0})
    assert all(r["temporal"]["base_score"] >= 1 for r in strict["items"])
    print("PASS live semantic threshold, weighted ranking and per-user popularity")


async def run():
    configure()
    site = Site(dataset="extended")
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "personainsight.mcp"],
        cwd=ROOT,
        env={**os.environ, "SITE_USER": "zhang", "SITE_DATASET": "extended"},
    )
    try:
        async with (
            stdio_client(params) as (recv, send),
            ClientSession(recv, send) as session,
        ):
            await session.initialize()
            await check(site, session)
    finally:
        site.db.close()
        site.engine.close()


if __name__ == "__main__":
    asyncio.run(run())
