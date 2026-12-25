"""Exercise the local DataVec adapter on an isolated table, without model calls."""

from datetime import date
from uuid import uuid4

from personainsight.providers.vector_store import OpenGaussStore, window


def run():
    store = OpenGaussStore("spark_persona_core_memory_vector_" + uuid4().hex[:12], 1024)
    x = [1.0] + [0.0] * 1023
    y = [0.0, 1.0] + [0.0] * 1022
    filters = {"user_id": "alice", "knowledge_level": "fact"}

    def fact(user, day, article):
        return {
            "user_id": user,
            "knowledge_level": "fact",
            "write_key": article,
            "event_day": day,
            "event_ms": day,
            "article_id": article,
            "data": "推理优化 vLLM",
        }

    try:
        store.insert(
            [x, y, x, x],
            [
                fact("alice", 20261221, "A"),
                fact("alice", 20261221, "A"),
                fact("bob", 20261221, "B"),
                fact("alice", 20261222, "C"),
            ],
            ["a", "b", "c", "d"],
        )
        assert store.page(filters, 0, events=True) == ([], 3, 2, None)
        rows, n, _, cursor = store.page(filters, 2, events=True)
        assert n == 3 and [r[0] for r in rows] == ["d", "a"]
        assert [r[0] for r in store.page(filters, 2, cursor, events=True)[0]] == ["b"]
        token = window.set((date(2026, 12, 21), date(2026, 12, 22)))
        try:
            hits = store.search("", x, 10, filters)
            assert [(h.id, h.score) for h in hits] == [("a", 1), ("b", 0)]
            for query in ("推理", "vLLM"):
                assert {h.id for h in store.keyword_search(query, 10, filters)} == {
                    "a",
                    "b",
                }
        finally:
            window.reset(token)
        store.update("a", y, dict(fact("alice", 20261221, "A"), data="编译器"))
        assert store.get("a").payload["data"] == "编译器"
        assert store.search("", x, 1, filters)[0].id == "d"
        assert {h.id for h in store.keyword_search("推理", 10, filters)} == {"b", "d"}
        store.delete("a")
        assert store.get("a") is None and store.col_info()["count"] == 3
        assert not store.list({"user_id": "alice' OR TRUE --"})[0]
        print("PASS DataVec, BM25, CRUD, subject/date filters, counts and pagination")
    finally:
        store.delete_col()


if __name__ == "__main__":
    run()
