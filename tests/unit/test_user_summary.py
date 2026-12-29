"""Check day boundaries, visibility and user-level counting without a database."""

from unittest import TestCase
from unittest.mock import Mock

from personainsight.core.config import timestamp
from personainsight.services.user_summary import summarize, user_row


class TestUserSummary(TestCase):
    now = timestamp("2026-12-24T10:00:00+08:00")

    def entry(self, state="succeeded", unconfirmed=0, **docs):
        site = Mock(uid="123", identity_id="profile")
        site.visible.return_value = docs
        site.get.return_value = ["隐藏"]
        site.sync_status.return_value = {"state": state, "unconfirmed": unconfirmed}
        site.execute.return_value.fetchone.return_value = (self.now,)
        return user_row(site, self.now)

    def test_distinct_users(self):
        event = {"action": "view", "occurred_at": "2026-12-23T16:00:00+00:00"}
        row = self.entry(
            a=event, b=event, c=dict(event, occurred_at="2026-12-23T15:59:59+00:00")
        )
        result = summarize([row], self.now)
        self.assertEqual(len(result["daily"]), 30)
        self.assertEqual([d["active"] for d in result["daily"][-3:]], [0, 1, 1])
        self.assertEqual(result["daily"][-1]["added"], 1)
        self.assertTrue(row[0]["active"])

    def test_hidden_and_future(self):
        at = self.now.isoformat()
        user, days = self.entry(
            profile={"name": "隐藏"},
            a={"action": "like", "occurred_at": at, "title": "隐藏"},
            b={
                "activity_type": "AI助手提问",
                "role": "user",
                "consent": False,
                "occurred_at": at,
            },
            c={"action": "view", "occurred_at": "2026-12-24T11:00:00+08:00"},
            d={"activity_type": "所在部门", "occurred_at": at},
        )
        self.assertFalse(days)
        self.assertIsNone(user["name"])
        self.assertIsNone(user["last_active"])

    def test_search_display_identity(self):
        entry = self.entry(profile={"name": "张三", "w3id": " Ab12 "})
        for query in ("ab12", "张三 AB12"):
            result = summarize([entry], self.now, q=query)
            self.assertEqual(result["users"][0]["w3id"], "Ab12")
        hidden = self.entry(profile={"name": "隐藏", "w3id": "Ab12"})
        self.assertFalse(summarize([hidden], self.now, q="ab12")["users"])

    def test_sync(self):
        self.assertEqual(self.entry("running")[0]["sync"], "pending")
        self.assertEqual(self.entry("succeeded", 1)[0]["sync"], "pending")
        self.assertEqual(self.entry("failed")[0]["sync"], "failed")
        self.assertEqual(self.entry("retry_wait")[0]["sync"], "failed")
        self.assertEqual(self.entry()[0]["sync"], "synced")
        self.assertFalse(summarize([], self.now)["users"])

    def test_large_registry_search_and_pagination(self):
        user, days = self.entry()
        entries = [
            (dict(user, uid=str(n), name="Alice" if n == 19999 else None), days)
            for n in reversed(range(10000, 20001))
        ]
        result = summarize(entries, self.now, page=2)
        self.assertEqual(result["total"], 10001)
        self.assertEqual(len(result["users"]), 10)
        self.assertEqual(result["users"][0]["uid"], "10010")
        result = summarize(entries, self.now, page=2000)
        self.assertEqual(result["page"], 1001)
        self.assertEqual(len(result["users"]), 1)
        for q in ("alice", "19999"):
            result = summarize(entries, self.now, scope="added", q=q)
            self.assertEqual(result["filtered_total"], 1)
            self.assertEqual(result["users"][0]["uid"], "19999")
            self.assertEqual(result["counts"]["synced"], 10001)
            self.assertEqual(result["daily"][-1]["added"], 10001)

    def test_scope_preserves_global_counts(self):
        entries = [
            self.entry(
                "failed", a={"action": "view", "occurred_at": self.now.isoformat()}
            ),
            self.entry("running"),
        ]
        for scope in ("active", "failed", "pending"):
            result = summarize(entries, self.now, scope=scope)
            self.assertEqual(result["filtered_total"], 1)
            self.assertEqual(result["total"], 2)
            self.assertEqual(result["daily"][-1]["active"], 1)
        self.assertFalse(summarize(entries, self.now, scope="synced")["users"])
