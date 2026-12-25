"""Read-only integration checks using the synchronized demo and live embeddings."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from math import isclose

from personainsight.core.config import configure, timestamp
from personainsight.engine.retrieval import Filters, retrieve
from personainsight.services.site import Site


def run():
    configure()
    site = Site("zhang", "extended")
    views = Filters(knowledge_level="fact", source_type="view")

    def search(mode, **kwargs):
        return retrieve(site, views, query="数据库系统", temporal_mode=mode, **kwargs)[
            "items"
        ]

    try:
        raw = site.engine.rows("数据库系统", limit=5, **views.terms())
        pure = search("semantic")
        assert [(r["id"], r["score"]) for r in raw] == [
            (r["memory_id"], r["score"]) for r in pure
        ]
        assert all(r["temporal"]["factor"] == 1 for r in pure)
        print("PASS semantic preserves native results")
        for mode, weight, half in [
            ("balanced", 0.3, 14),
            ("recent", 0.7, 7),
            ("balanced", 0.5, 3),
        ]:
            overrides = (
                {"time_weight": weight, "half_life_days": half} if half == 3 else {}
            )
            hits = search(mode, **overrides)
            assert len(hits) == 5 and [r["score"] for r in hits] == sorted(
                (r["score"] for r in hits), reverse=True
            )
            for row in hits:
                age = (site.now.date() - timestamp(row["occurred_at"]).date()).days
                t = row["temporal"]
                assert t["age_days"] == age
                assert isclose(
                    row["score"],
                    t["base_score"] * (1 - weight + weight * 2 ** (-age / half)),
                )
            print("PASS", mode, weight, half, hits[0]["occurred_at"])

        day = site.now.date() - timedelta(days=1)
        end = day + timedelta(days=1)
        single = retrieve(
            site,
            Filters(**views.model_dump(exclude_none=True), event_date=day),
            query="推理",
            limit=20,
        )
        exact = retrieve(site, views, start=day, end=end, limit=20)
        assert exact["count"] == len(single["items"]) > 0
        assert {r["memory_id"] for r in single["items"]} == {
            r["memory_id"] for r in exact["items"]
        }
        assert not search(
            "recent", start=end + timedelta(days=1), end=end + timedelta(days=2)
        )
        print("PASS event_date, inclusive start, exclusive end and empty range")

        def scoped(window):
            lo, hi = window
            rows = site.engine.request(
                "POST",
                "/search",
                json={
                    "filters": {"user_id": site.subject, **views.terms()},
                    "query": "推理优化",
                    "top_k": 5,
                    "search_time": {
                        "as_of": end.isoformat(),
                        "start": lo.isoformat(),
                        "end": hi.isoformat(),
                        "temporal_mode": "recent",
                    },
                },
            )["results"]
            assert rows and all(
                lo <= timestamp(r["metadata"]["occurred_at"]).date() < hi for r in rows
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(scoped, [(day, end), (day - timedelta(days=14), day)]))
        print("PASS concurrent disjoint date windows")

        docs = site.visible()
        for level in ("memory", "observation", "profile"):
            f = Filters(knowledge_level=level)
            hits = retrieve(
                site, f, query="推理优化", temporal_mode="recent", limit=20
            )["items"]
            assert hits
            for r in hits:
                dates = [
                    timestamp(docs[k]["occurred_at"])
                    for k in r["refs"]
                    if docs[k].get("occurred_at")
                ]
                if dates:
                    assert timestamp(r["evidence_start_at"]) == min(dates)
                    assert timestamp(r["temporal"]["reference_at"]) == max(dates)
            assert not retrieve(
                site, f, query="推理优化", start=end + timedelta(days=1)
            )["items"]
        print("PASS derived layers use dated evidence")
        undated = retrieve(
            site,
            Filters(knowledge_level="fact", document_id=site.identity_id),
            query="身份",
            temporal_mode="recent",
        )["items"]
        assert (
            undated
            and undated[0]["temporal"]["age_days"] is None
            and undated[0]["temporal"]["factor"] == 1
        )
        assert all(
            r["status"] == "active"
            for r in retrieve(
                site,
                Filters(knowledge_level="fact", source_type="view", status="active"),
                query="数据库系统",
                temporal_mode="balanced",
            )["items"]
        )
        print("PASS undated identity and independent lifecycle filter")
        for invalid in (
            {"start": end, "end": day},
            {"time_weight": 1.1},
            {"half_life_days": 0},
            {"temporal_mode": "unknown"},
        ):
            try:
                retrieve(site, views, query="测试", **invalid)
            except ValueError:
                continue
            raise AssertionError(invalid)
        print("PASS invalid ranges and parameters rejected")
    finally:
        site.db.close()
        site.engine.close()


if __name__ == "__main__":
    run()
