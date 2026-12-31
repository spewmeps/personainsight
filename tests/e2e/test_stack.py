"""Verify the live deployment and both published datasets, without creating records."""

import argparse
from collections import Counter

import httpx
from personainsight.core.config import configure
from personainsight.core.credentials import DASHBOARD_URL, SERVER_URL
from personainsight.engine.knowledge import LEVELS, metadata
from personainsight.engine.lifecycle.policy import category
from personainsight.engine.observations import CATEGORIES, DIRECTION_GROUP, MODELS
from personainsight.repositories.database import legacy_files, transaction
from personainsight.services.site import Site


def run(user="zhang"):
    configure()
    with httpx.Client(timeout=30, trust_env=False) as client:

        def read(url, **kwargs):
            return client.get(url, **kwargs).raise_for_status().json()

        assert client.get(SERVER_URL + "/memories").status_code == 401
        assert client.get(SERVER_URL + "/site/sources").status_code == 401
        assert read(DASHBOARD_URL + "/api/health")["status"] == "ok"
        from tests.e2e.test_console import login

        login(client)
        proxy = DASHBOARD_URL + "/mem0-api"
        settings = read(proxy + "/configure")
        assert settings["history_db_path"] == "opengauss://mem0/history"
        assert not legacy_files()
        with transaction() as cur:
            cur.execute(
                "SELECT 1 FROM spark_persona_console_auth_account WHERE role='admin'"
            )
            assert cur.fetchone()
            cur.execute(
                "SELECT DISTINCT memory_id FROM spark_persona_core_memory_history"
            )
            history_ids = {row[0] for row in cur}
            for table in (
                "spark_persona_core_memory_message",
                "spark_persona_core_auth_api_key",
                "spark_persona_core_system_config",
                "spark_persona_console_auth_refresh_token",
                "spark_persona_core_source_record",
                "spark_persona_core_sync_user_state",
                "spark_persona_core_sync_task",
                "spark_persona_core_sync_pending_user",
                "spark_persona_core_source_revision",
            ):
                cur.execute(f"SELECT 1 FROM {table} LIMIT 1")
        print("openGauss admin, history and site tables verified")
        store = settings["vector_store"]
        assert store["provider"] == "opengauss"
        config = store["config"]
        name = config["collection_name"]
        import re

        assert re.fullmatch(r"spark_persona_core_memory_vector_[a-f0-9]{12}", name)
        with transaction() as cur:
            cur.execute(
                f"SELECT count(*), min(vector_dims(embedding)), max(vector_dims(embedding)) FROM {name}"
            )
            count, low, high = cur.fetchone()
            assert low == high == config["embedding_model_dims"]
        rows = []
        while len(rows) < count:
            page = read(
                proxy + "/site/index/dashboard",
                params={"limit": 250, "after": rows[-1]["id"] if rows else ""},
            )
            assert page["count"] == count and page["results"]
            rows.extend(page["results"])
        assert len({r["id"] for r in rows}) == len(rows) == count
        users = Counter(row.get("user_id") for row in rows)
        for entity in read(proxy + "/entities"):
            if entity["type"] == "user":
                assert entity["total_memories"] == users[entity["id"]]
        for dataset in ["baseline", "extended"]:
            site = Site(user=user, dataset=dataset)
            try:
                pub = site.publication()
                profile = read(
                    proxy + "/site/profile", params={"user": user, "dataset": dataset}
                )
                assert profile["subject"] == site.subject
                assert profile["fields"] == pub["fields"]
                catalog = read(
                    proxy + "/site/sources", params={"user": user, "dataset": dataset}
                )
                assert len(catalog["sources"]) == 21 and len(catalog["groups"]) == 4
                assert (
                    catalog["sync"]["state"] == "succeeded"
                    and catalog["sync"]["unconfirmed"] == 0
                )
                assert (
                    len({d for g in catalog["groups"] for d in g["directions"]}) == 8
                )
                assert [
                    s["id"] for s in catalog["sources"] if "work" in s["groups"]
                ] == [9, 11, 15, 16, 17, 18, 19, 20, 22]
                assert (
                    len(catalog["models"]) == 4
                    and profile["fields"].keys() <= MODELS.keys()
                )
                docs = site.visible()
                assert catalog["count"] == sum(
                    category(r) in CATEGORIES and category(r) != "关注的技术要素"
                    for r in docs.values()
                )
                assert sum(s["active"] for s in catalog["sources"]) == catalog["active"]
                assert len(profile["fields"]) == len(profile["memories"])
                for c in profile["memories"].values():
                    assert c["metadata"]["model_key"] == c["field"]
                expected = pub["memories"]
                from personainsight.core.config import encode
                from personainsight.engine.lifecycle.policy import evaluate

                states = evaluate(docs, site.now)
                facts = [c for c in expected.values() if c["kind"] == "fact"]
                assert {c["metadata"]["document_id"] for c in facts} == {
                    key
                    for key in docs
                    if states[key] != "future" and not site.blocked(encode(docs[key]))
                }
                assert all(
                    c["metadata"]["status"] == states[c["refs"][0]] for c in facts
                )
                if dataset == "extended":
                    assert len(facts) > 1000
                    stats = site.engine.page(
                        {"knowledge_level": "fact", "source_type": "view"}, limit=0
                    )
                    views = [c for c in facts if c["metadata"]["source_type"] == "view"]
                    assert stats["count"] == len(views) and stats["articles"] == len(
                        {c["metadata"]["article_id"] for c in views}
                    )
                for c in expected.values():
                    if c["kind"] != "observation":
                        continue
                    group = DIRECTION_GROUP[c["field"]]
                    assert group == c["metadata"]["observation_group"]
                    assert all(
                        group in CATEGORIES[category(docs[k])] for k in c["refs"]
                    )
                    articles = {
                        docs[k]["article_id"]
                        for k in c["refs"]
                        if docs[k].get("article_id")
                    }
                    assert c["metadata"]["cross_article"] == (len(articles) >= 2)
                    assert c["metadata"]["article_count"] == len(articles)
                assert site.profiles() == profile["fields"]
                for level in LEVELS:
                    subset = {
                        mid: c for mid, c in expected.items() if c["kind"] == level
                    }
                    listed = site.engine.rows(knowledge_level=level)
                    assert {
                        r["id"]
                        for r in listed
                        if (r.get("metadata") or {}).get("write_key")
                    } == subset.keys()
                    for row in listed:
                        if row["id"] in subset:
                            claim = subset[row["id"]]
                            assert metadata(claim).items() <= row["metadata"].items()
                            assert claim["metadata"]["evidence_count"] == len(
                                set(claim["refs"])
                            )
                    if level in ("profile", "observation"):
                        response = read(
                            proxy + "/site/profile",
                            params={
                                "user": user,
                                "dataset": dataset,
                                "knowledge_level": level,
                            },
                        )
                        assert response["memories"] == subset
                        assert set(response["documents"]) == {
                            ref for c in subset.values() for ref in c["refs"]
                        }
                    print(dataset, level, len(subset))
                actual = {
                    r["id"]: r["memory"]
                    for r in site.engine.rows()
                    if (r.get("metadata") or {}).get("write_key")
                }
                assert actual == {mid: c["text"] for mid, c in expected.items()}
                assert expected.keys() <= history_ids
                assert site.engine.history(next(iter(expected)))
                print(dataset, len(actual), "memories verified")
            finally:
                site.engine.close()
                site.db.close()
        print("openGauss", name, high, count, "documents")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", choices=["zhang", "yi"], default="zhang")
    run(parser.parse_args().user)
