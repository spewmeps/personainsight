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

    def test_sync(self):
        self.assertEqual(self.entry("running")[0]["sync"], "pending")
        self.assertEqual(self.entry("succeeded", 1)[0]["sync"], "pending")
        self.assertEqual(self.entry("failed")[0]["sync"], "failed")
        self.assertEqual(self.entry("retry_wait")[0]["sync"], "failed")
        self.assertEqual(self.entry()[0]["sync"], "synced")
        self.assertFalse(summarize([], self.now)["users"])
