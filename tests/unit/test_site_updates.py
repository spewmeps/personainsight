from datetime import datetime
from unittest import TestCase
from unittest.mock import Mock, patch

from personainsight.api.site_data import (
    focus_samples,
    last_updates,
    recent_activity,
    sources,
)


class SiteUpdateTests(TestCase):
    @patch("personainsight.api.site_data.Site")
    def test_catalog_combines_comment_pages_and_excludes_retired_follows(
        self, site_cls
    ):
        site = site_cls.return_value
        site.get.side_effect = lambda key, default=None: default
        site.now = datetime.fromisoformat("2026-12-10T00:00:00+08:00")
        site.visible.return_value = {
            "old": {
                "activity_type": "评论内容",
                "occurred_at": "2026-01-01T00:00:00+08:00",
            },
            "new": {"action": "comment", "occurred_at": "2026-12-01T00:00:00+08:00"},
            "retired": {"activity_type": "关注的技术要素", "topic": "推理"},
        }
        page = sources(Mock(), user="100001", source="评论内容", offset=0, limit=1)
        self.assertEqual((page["count"], page["active"], page["total"]), (2, 1, 2))
        self.assertEqual(page["records"][0]["id"], "new")
        kinds = {item["name"]: item for item in page["sources"]}
        self.assertNotIn("关注的技术要素", kinds)
        self.assertNotIn("发布评论", kinds)
        comments = kinds["评论内容"]
        self.assertEqual((comments["count"], comments["active"]), (2, 1))
        self.assertEqual(set(comments["groups"]), {"reading", "expertise"})
        self.assertEqual(len(comments["directions"]), len(set(comments["directions"])))
        next_page = sources(Mock(), user="100001", source="发布评论", offset=1, limit=1)
        self.assertEqual(next_page["records"][0]["id"], "old")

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
