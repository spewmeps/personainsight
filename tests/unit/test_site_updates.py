from datetime import datetime
from unittest import TestCase
from unittest.mock import Mock

from personainsight.api.site_data import focus_samples, last_updates, recent_activity


class SiteUpdateTests(TestCase):
    def test_preview_only_shows_distinct_active_follows(self):
        docs = {
            "old": {"activity_type": "订阅品牌", "brand": "推理"},
            "new": {"activity_type": "订阅品牌/技术方向", "brand": "推理"},
            "cancelled": {"activity_type": "订阅品牌/技术方向", "brand": "退订"},
            "blocked": {"activity_type": "关注的技术要素", "topic": "屏蔽"},
            "chat": {"activity_type": "AI助手提问", "topic": "授权消息"},
            "event": {"activity_type": "报名", "topic": "研讨会"},
        }
        states = dict.fromkeys(docs, "active")
        states.update(cancelled="ended", blocked="blocked")
        self.assertEqual(focus_samples(docs, states), {"订阅品牌/技术方向": ["推理"]})

    def test_recent_activity_is_scoped_and_newest_first(self):
        docs = {
            str(i): {
                "activity_type": "报名",
                "activity": f"研讨会{i}",
                "occurred_at": f"2026-12-0{i}T12:00:00+08:00",
            }
            for i in range(1, 9)
        }
        docs["chat"] = {
            "activity_type": "AI助手提问",
            "content": "未授权",
            "role": "user",
            "occurred_at": "2026-12-09T10:00:00+08:00",
        }
        states = dict.fromkeys(docs, "active")
        states.update({"8": "blocked", "7": "ended"})
        rows = recent_activity(docs, states)
        self.assertEqual([r["id"] for r in rows], ["6", "5", "4", "3", "2"])
        self.assertEqual(rows[0]["title"], "研讨会6")

    def test_latest_per_level_across_time_zones(self):
        site = Mock()
        source = datetime.fromisoformat("2026-12-29T10:00:00+08:00")
        site.execute.return_value.fetchone.return_value = (source,)

        def claim(kind, value):
            return {"kind": kind, "metadata": {"updated_time": value}}

        published = {
            "memories": {
                "a": claim("memory", "2026-12-29T03:00:00+00:00"),
                "b": claim("memory", "2026-12-29T09:00:00+08:00"),
                "c": claim("observation", "2026-12-28T03:00:00+00:00"),
                "d": claim("fact", "2026-12-30T03:00:00+00:00"),
            }
        }
        self.assertEqual(
            last_updates(site, published),
            {
                "source": source,
                "memory": datetime.fromisoformat("2026-12-29T11:00:00+08:00"),
                "observation": datetime.fromisoformat("2026-12-28T11:00:00+08:00"),
                "profile": None,
            },
        )

    def test_no_changes_or_publication(self):
        site = Mock()
        site.execute.return_value.fetchone.return_value = (None,)
        self.assertEqual(
            last_updates(site, None),
            dict.fromkeys(("source", "memory", "observation", "profile")),
        )
