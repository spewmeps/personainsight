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

    def test_limits(self):
        for params in ({"page": 0}, {"page_size": 101}, {"scope": "unknown"}):
            self.assertEqual(self.client.get(self.url, params=params).status_code, 422)

    @patch.object(overview, "_cache", {})
    @patch.object(overview, "transaction")
    def test_cold_start_and_invalidation(self, transaction):
        owners = [f"scope:{n}" for n in range(65)]
        revision = 1
        task = "succeeded"
        loaded = []
        cur = transaction.return_value.__enter__.return_value

        def execute(sql, params=None):
            if "SELECT i.owner_id" in sql:
                rows = [
                    (
                        o,
                        '"instance"',
                        revision if o == owners[0] else 1,
                        False,
                        False,
                        True,
                    )
                    for o in owners
                ]
            elif "SELECT owner_id,id,body" in sql:
                loaded.extend(params[0])
                rows = [(o, "profile:P01:v1", '{"name":"Alice"}') for o in params[0]]
            elif "SELECT owner_id,key,value" in sql:
                rows = [(owners[0], "blocked", '["Alice"]')] if revision == 2 else []
            elif "SELECT owner_id,state" in sql:
                rows = [(o, task) for o, _ in params[0]]
            else:
                rows = []
            cur.__iter__.return_value = rows

        cur.execute.side_effect = execute
        with patch.object(overview, "monotonic", side_effect=[0, 6]):
            response = self.client.get(self.url)
            self.assertEqual(response.status_code, 202)
            self.assertNotIn("users", response.json())
        data = self.client.get(self.url).json()
        self.assertEqual(len(data["users"]), 10)
        self.assertEqual(data["counts"]["synced"], 65)
        self.assertCountEqual(loaded, owners)
        loaded.clear()
        task = "failed"
        self.assertEqual(self.client.get(self.url).json()["counts"]["failed"], 65)
        self.assertFalse(loaded)
        revision = 2
        data = self.client.get(self.url, params={"q": "alice"}).json()
        self.assertEqual(data["filtered_total"], 64)
        self.assertEqual(loaded, [owners[0]])
