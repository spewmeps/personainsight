from unittest import TestCase
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from personainsight.api import console
from personainsight.services import overview


class OverviewTests(TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(console.router)
        app.dependency_overrides[console.require_admin] = lambda: True
        self.client = TestClient(app)
        self.url = "/site/console/users"

    @patch.object(console, "detail_requested")
    @patch.object(overview, "transaction")
    def test_totals_skip_activity_and_detail_refresh(self, transaction, requested):
        cur = transaction.return_value.__enter__.return_value
        cur.__iter__.return_value = [("synced", 6, 2, 1), ("pending", 3, 1, 0)]
        response = self.client.get("/site/console/user-totals")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["total"], data["added"], data["yesterday"]), (9, 3, 1))
        self.assertEqual(data["counts"], {"synced": 6, "pending": 3, "failed": 0})
        self.assertNotIn("users", data)
        self.assertNotIn("daily", data)
        cur.execute.assert_called_once()
        sql = cur.execute.call_args.args[0]
        self.assertNotIn("source_record", sql)
        self.assertNotIn("source_overview", sql)
        requested.set.assert_not_called()
        cur.__iter__.return_value = []
        self.assertEqual(
            self.client.get("/site/console/user-totals").json()["total"], 0
        )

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
                task,
                False,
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
