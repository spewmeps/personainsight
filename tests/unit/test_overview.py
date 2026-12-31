import json
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from personainsight.api import console
from personainsight.engine.retrieval import Filters, retrieve
from personainsight.services import overview


class OverviewTests(TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(console.router)
        app.dependency_overrides[console.require_admin] = lambda: True
        self.client = TestClient(app)
        self.url = "/site/console/users"

    @patch.object(console, "index_totals", return_value={"total": 43, "today": 8})
    @patch.object(console, "detail_requested")
    @patch.object(overview, "transaction")
    def test_totals_skip_activity_and_detail_refresh(
        self, transaction, requested, indexes
    ):
        cur = transaction.return_value.__enter__.return_value
        cur.__iter__.return_value = [("synced", 6, 2, 1), ("pending", 3, 1, 0)]
        cur.fetchone.return_value = (24, 6)
        response = self.client.get("/site/console/user-totals")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["total"], data["added"], data["yesterday"]), (9, 3, 1))
        self.assertEqual(data["counts"], {"synced": 6, "pending": 3, "failed": 0})
        self.assertEqual(data["indexes"], {"total": 43, "today": 8})
        self.assertEqual(indexes.call_args.args[0].isoformat(), data["as_of"])
        self.assertNotIn("users", data)
        self.assertNotIn("daily", data)
        self.assertEqual(data["retrievals"], {"total": 24, "today": 6})
        user_query, retrieval_query = cur.execute.call_args_list
        sql = user_query.args[0]
        day, tenant, end = retrieval_query.args[1]
        self.assertEqual(day.isoformat(), data["as_of"][:10])
        self.assertEqual(day, end)
        self.assertEqual(tenant, overview.os.getenv("MEM0_TENANT", "demo"))
        self.assertNotIn("source_record", sql)
        self.assertNotIn("source_overview", sql)
        requested.set.assert_not_called()
        cur.__iter__.return_value = []
        cur.fetchone.return_value = (0, 0)
        empty = self.client.get("/site/console/user-totals").json()
        self.assertEqual(empty["total"], 0)
        self.assertEqual(empty["retrievals"], {"total": 0, "today": 0})

    @patch.object(console, "transaction")
    @patch.object(console, "table", return_value="test_vectors")
    @patch.object(console, "current_indexes")
    def test_index_counts_use_beijing_day_and_registered_subjects(
        self, current, table, transaction
    ):
        now = overview.datetime(2026, 12, 31, 23, 59, tzinfo=overview.TZ)
        cur = transaction.return_value.__enter__.return_value
        current.return_value = {}
        self.assertEqual(console.index_totals(now), {"total": 0, "today": 0})
        table.assert_not_called()
        current.return_value = {"subject-1": (), "subject-2": ()}
        cur.fetchone.return_value = (11, 3)
        self.assertEqual(console.index_totals(now), {"total": 11, "today": 3})
        sql, (start, end, subjects) = cur.execute.call_args.args
        self.assertIn("write_key", sql)
        self.assertEqual(start.isoformat(), "2026-12-31T00:00:00+08:00")
        self.assertEqual(end.isoformat(), "2027-01-01T00:00:00+08:00")
        self.assertEqual(subjects, ("subject-1", "subject-2"))

    @patch.object(console, "transaction")
    @patch.object(console, "current_indexes", return_value={})
    def test_all_users_only_lists_extended_records(self, current, transaction):
        url = "/site/console/records"
        params = {"view": "memories", "all_users": "true"}
        self.assertEqual(
            self.client.get(url, params=params).json(), {"count": 0, "results": []}
        )
        for extra in (
            {"view": "jobs"},
            {"view": "archive"},
            {"item": "1"},
            {"uid": "1"},
            {"dataset": "baseline"},
        ):
            self.assertEqual(
                self.client.get(url, params=params | extra).status_code, 400
            )
        current.assert_called_once()

    @patch.object(console, "transaction")
    @patch.object(console, "current_indexes", return_value={"subject": ("123",)})
    @patch.object(console, "table", return_value="idx")
    @patch.object(console, "registered_site")
    @patch.object(console, "verified")
    @patch.object(console, "rows")
    def test_index_pages_use_their_level_and_owner(
        self, rows, verified, registered, table, current, transaction
    ):
        cur = transaction.return_value.__enter__.return_value
        cur.fetchone.return_value = (38,)
        site = registered.return_value.__enter__.return_value
        site.uid = "123"
        site.manifest.return_value = {"memories": {"mid": {}}}
        for view, kind in console.LEVEL.items():
            rows.return_value = [
                {
                    "subject": "subject",
                    "id": "mid",
                    "payload": {"memory_sources": "来源", "extraction": "明确"},
                }
            ]
            response = self.client.get(
                "/site/console/records",
                params={"view": view, "all_users": "true", "offset": 20, "limit": 10},
            )
            self.assertEqual(response.status_code, 200)
            sql, args = cur.execute.call_args.args
            self.assertIn("knowledge_level'=%s", sql)
            self.assertEqual(args, [("subject",), kind, 10, 20])
            result = response.json()
            self.assertEqual(result["count"], 38)
            row = result["results"][0]
            self.assertEqual(row["uid"], "123")
            self.assertNotIn("payload", row)
            self.assertEqual("memory_sources" in row, view == "notes")
        self.assertEqual(verified.call_count, len(console.LEVEL))

    def test_source_visibility_is_scoped_by_owner_even_for_identical_ids(self):
        cur = MagicMock()
        cur.__iter__.side_effect = [
            iter(
                [
                    ("t:1", "spark_articles", "{}"),
                    ("t:2", "spark_articles", "{}"),
                    ("t:1", "blocked", '["hidden"]'),
                    ("t:2", "revoked", '["revoked"]'),
                ]
            ),
            iter(
                [
                    ("t:1", "same", '{"activity_type":"浏览内容"}'),
                    ("t:1", "secret", '{"text":"hidden"}'),
                    ("t:2", "same", '{"activity_type":"收藏内容"}'),
                    ("t:2", "deleted", '{"article_id":"revoked"}'),
                    ("t:2", "profile:P01:v1", "{}"),
                ]
            ),
        ]
        sql, args = console.all_sources_sql(cur, console.datetime.now(console.TZ))
        self.assertIn("a.value->>2=d.owner_id AND a.value->>3=d.id", sql)
        self.assertEqual(
            list(json.loads(args[0]).values()),
            [
                ["浏览内容", "active", "t:1", "same"],
                ["收藏内容", "active", "t:2", "same"],
            ],
        )

    @patch.object(console, "transaction")
    @patch.object(console, "all_sources_sql", return_value=("SELECT 1", []))
    @patch.object(
        console, "rows", return_value=[{"uid": "1", "id": "x", "content": "{}"}]
    )
    def test_all_sources_do_not_require_publication(self, rows, sources, transaction):
        cur = transaction.return_value.__enter__.return_value
        cur.fetchone.return_value = (1,)
        response = self.client.get(
            "/site/console/records", params={"view": "sources", "all_users": "true"}
        )
        self.assertEqual(
            response.json()["results"], [{"uid": "1", "id": "x", "body": {}}]
        )
        self.assertIn("id DESC,uid LIMIT", cur.execute.call_args.args[0])

    @patch.object(console, "transaction")
    def test_directory_visibility_dates_and_status(self, transaction):
        cur = transaction.return_value.__enter__.return_value
        start = overview.datetime(2025, 12, 31, 16, tzinfo=overview.TZ)
        midnight = start.replace(hour=0) + overview.timedelta(days=1)
        cur.__iter__.return_value = [
            (
                "scope:1",
                midnight,
                "failed",
                "timeout",
                "v2",
                '{"name":"张三","w3id":"A01","department":"研发部"}',
                None,
                None,
            ),
            (
                "scope:2",
                start,
                "pending",
                None,
                None,
                '{"name":"李四","department":"研发部"}',
                '["李四"]',
                None,
            ),
            ("scope:3", None, "synced", None, "v1", None, None, None),
        ]

        def query(**params):
            response = self.client.get("/site/console/user-list", params=params)
            self.assertEqual(response.status_code, 200)
            self.assertIn(overview.REGISTERED_USERS, cur.execute.call_args.args[0])
            return response.json()

        result = query(scope="failed", start="2026-01-01", end="2026-01-01")
        self.assertEqual(result["filtered_total"], 1)
        self.assertEqual(result["users"][0]["task"], "v2")
        self.assertEqual(result["users"][0]["error"], "timeout")
        self.assertEqual(query(q="研发")["total"], 1)
        self.assertEqual(query(q="a01")["total"], 1)
        self.assertEqual(query(q="李四")["total"], 0)
        second = query(page=2, page_size=1)
        self.assertEqual(second["counts"], {"synced": 1, "failed": 1, "pending": 1})
        self.assertEqual(second["users"][0]["uid"], "2")
        self.assertNotIn("department", second["users"][0])
        self.assertEqual(query(start="2025-12-31", end="2025-12-31")["total"], 1)
        self.assertEqual(query()["total"], 3)

    def test_count_only_completed_retrievals(self):
        site = Mock(tenant="demo")
        site.manifest.return_value = {"version": "v1"}
        site.engine.page.return_value = {"results": []}
        self.assertEqual(retrieve(site, Filters())["items"], [])
        site.execute.assert_called_once()
        self.assertEqual(site.execute.call_args.args[1][0], "demo")
        site.engine.page.return_value = {"results": []}
        site.manifest.side_effect = [{"version": "v1"}, {"version": "v2"}]
        with self.assertRaisesRegex(RuntimeError, "来源发生变化"):
            retrieve(site, Filters())
        site.execute.assert_called_once()

    def test_limits(self):
        for params in ({"page": 0}, {"page_size": 101}, {"scope": "unknown"}):
            self.assertEqual(self.client.get(self.url, params=params).status_code, 422)

    @patch.object(overview, "transaction")
    @patch.object(console, "detail_requested")
    def test_progress_and_live_task_status(self, requested, transaction):
        cur = transaction.return_value.__enter__.return_value
        now = overview.datetime.now(overview.TZ)
        prefix = overview.digest(["demo", "extended", None]) + ":"

        def row(uid, day, version, task):
            return (
                prefix + uid,
                '"instance"',
                True,
                day,
                None,
                None,
                "Alice",
                None,
                None,
                "",
                version,
                "synced" if task == "succeeded" else "failed",
            )

        ready = row("1", now.date(), "v1", "succeeded")
        cur.__iter__.return_value = [ready, row("2", None, None, None)]
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 202)
        requested.set.assert_called_once()
        data = response.json()
        self.assertEqual((data["ready"], data["total"]), (1, 2))
        self.assertNotIn("users", data)
        self.assertEqual(data["preview"]["counts"]["synced"], 1)
        cur.__iter__.return_value = [
            row("1", now.date(), "v1", "failed"),
            row("2", now.date(), "", None),
        ]
        data = self.client.get(self.url).json()
        self.assertEqual(data["counts"]["failed"], 1)
        self.assertEqual(data["invalid"], 1)
        for call in cur.execute.call_args_list:
            self.assertNotIn("source_record", call.args[0])

    @patch.object(overview, "transaction")
    def test_busy_builder_does_not_read_sources(self, transaction):
        cur = transaction.return_value.__enter__.return_value
        cur.fetchone.return_value = (False,)
        self.assertIsNone(overview.refresh_batch("demo"))
        self.assertEqual(cur.execute.call_count, 2)
