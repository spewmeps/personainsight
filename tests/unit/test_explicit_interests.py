from collections import defaultdict
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from personainsight.core.config import TZ
from personainsight.engine.compute import (
    Work,
    definitions,
    descriptor,
    guard,
    output_hash,
)
from personainsight.engine.knowledge import annotate
from personainsight.engine.lifecycle.policy import evaluate
from personainsight.engine.observations import catalog
from personainsight.engine.profiles import build, preference_quote
from personainsight.models.registry import OBSERVATIONS, PROFILES
from personainsight.workers.pools import Limits, Resources
from personainsight.workers.spark import profile_rows


class InterestTests(TestCase):
    def setUp(self):
        self.resources = self.enterContext(Resources(Limits()))
        now = datetime(2026, 12, 1, tzinfo=TZ)
        self.site = SimpleNamespace(
            uid="42",
            now=now,
            today=now,
            identity_id="identity",
            subject="42",
            get={}.get,
            articles={},
            topics={"推理"},
            visible=Mock(return_value={}),
        )
        self.calls = []
        self.docs = {}

    def message(self, text, **kwargs):
        return dict(
            {
                "content": text,
                "message_id": "m",
                "role": "user",
                "occurred_at": self.site.now.isoformat(),
                "consent": True,
            },
            **kwargs,
        )

    def generate(self, prompt, payload, trace):
        self.calls.append(payload)
        result = {field: {"text": "", "refs": []} for field in payload["tasks"]}
        result["memories"] = [
            {"ref": i, "quote": "以后优先推荐工程案例"}
            for i in payload["memory_candidates"]
        ]
        result["follows"] = [
            {
                "ref": i,
                "topic": "推理",
                "action": "unfollow"
                if "取消" in payload["records"][i]["content"]
                else "follow",
            }
            for i in payload["follow_candidates"]
        ] + [
            {"ref": 999, "topic": "推理", "action": "follow"},
            {"ref": 1, "topic": "虚构主题", "action": "follow"},
        ]
        return result

    def sync(self, previous=None, work=None):
        active = set(OBSERVATIONS)
        work = work or SimpleNamespace(
            targets=active,
            needed=active,
            models={"interests"},
            carry={},
            topic_work=True,
            preference_work=True,
            cached=Mock(return_value=None),
            record=Mock(),
        )
        cache, claims = build(
            self.site,
            self.docs,
            {"summary_inputs": previous or {}},
            work=work,
            states=evaluate(self.docs, self.site.now),
            resources=self.resources,
            priority=1,
            generate=self.generate,
        )
        return cache, [c for c in claims if c["kind"] in ("memory", "profile")]

    def test_all_sources_have_destinations(self):
        data = catalog()
        self.assertEqual(
            [len(data[k]) for k in ("sources", "groups", "models")], [23, 4, 4]
        )
        self.assertEqual(sum(len(g["directions"]) for g in data["groups"]), 8)
        self.assertTrue(all(x["directions"] for x in data["sources"]))
        self.assertEqual(
            [x["id"] for x in data["sources"] if x["memory"]], [7, 13, 14, 18]
        )

    def test_full_memory_and_bounded_profile(self):
        self.docs = {
            str(i): {
                "activity_type": "关注的技术要素",
                "topic": f"面向异构计算集群的分布式大模型工程化推理平台关键技术方向{i:02}",
            }
            for i in range(10)
        }
        _, rows = self.sync()
        self.assertEqual(len(rows), 11)
        profile = rows[-1]
        self.assertEqual(profile["kind"], "profile")
        self.assertLessEqual(len(profile["text"]), PROFILES["interests"].max_chars)
        self.assertLess(len(profile["refs"]), 10)
        for m in rows[:-1]:
            self.assertEqual(
                m["topic"] in profile["text"], m["refs"][0] in profile["refs"]
            )

    def test_subscription_keys_share_persistent_state(self):
        groups = defaultdict(list)
        name = "订阅品牌/技术方向"
        profile_rows(
            {"订阅品牌": ["推理"], name: [{"direction": "计算"}]}, "2025-01-01", groups
        )
        self.assertEqual(set(groups), {name})
        self.docs = {r["brand"]: dict(r, activity_type=name) for r in groups[name]}
        _, rows = self.sync()
        self.assertEqual(
            {r["topic"] for r in rows if r["kind"] == "memory"}, {"推理", "计算"}
        )
        self.docs["cancel"] = dict(
            self.docs["推理"],
            action="unsubscribe",
            occurred_at=self.site.now.isoformat(),
        )
        _, rows = self.sync()
        self.assertEqual([r["topic"] for r in rows if r["kind"] == "memory"], ["计算"])

    def test_brand_distinct_from_topic_and_unsubscribe(self):
        self.docs = {
            "follow": {"activity_type": "关注的学术领域", "subfield": "推理"},
            "relation:x": {"target": "推理"},
            "brand": {
                "activity_type": "订阅品牌",
                "brand": "推理",
                "occurred_at": self.site.now.isoformat(),
            },
            "chat:a": self.message("我正在关注推理"),
        }
        cache, rows = self.sync()
        self.assertEqual(len(rows), 3)
        self.assertEqual(set(rows[0]["refs"]), {"follow", "relation:x", "chat:a"})
        self.assertEqual(rows[1]["text"], "用户通过订阅持续关注推理")
        index = {k: {"source_code": descriptor(k, v)[0]} for k, v in self.docs.items()}
        annotate(self.site, rows, None, index)
        self.assertEqual(rows[0]["metadata"]["extraction"], "规则与模型提取")
        self.assertEqual(rows[1]["metadata"]["memory_sources"], "订阅品牌/技术方向")
        self.docs["unsubscribe"] = {**self.docs["brand"], "action": "unsubscribe"}
        _, rows = self.sync(cache)
        self.assertEqual(len(rows), 2)
        self.assertNotIn("品牌", rows[-1]["text"])

    def test_dual_message_cache_and_revocation(self):
        self.docs["chat:a"] = self.message("我最近关注推理，以后优先推荐工程案例。")
        cache, rows = self.sync()
        self.assertEqual(
            [r["field"] for r in rows], ["interests", "preferences", "interests"]
        )
        self.assertIn("近期", rows[0]["text"])
        self.assertEqual(rows[1]["text"], "以后优先推荐工程案例")
        self.assertEqual((cache, rows), self.sync(cache))
        self.assertEqual(len(self.calls), 1)
        self.docs.clear()
        cache, rows = self.sync(cache)
        self.assertEqual(rows, [])
        self.assertFalse(cache["declarations"])

    def test_only_authorized_declarations_outside_sample(self):
        self.docs = {
            "chat:invalid": self.message("我关注推理", consent=False),
            "chat:assistant": self.message("我关注推理", role="assistant"),
            "chat:expired": self.message(
                "最近关注推理",
                long_term_preference=True,
                occurred_at=(self.site.now - timedelta(days=31)).isoformat(),
            ),
            "post": {"activity_type": "发布内容", "summary": "我关注推理"},
            "share": {"action": "share", "title": "我关注推理"},
            "comment": {"action": "comment", "content": "我关注推理"},
            **{f"chat:{i}": self.message("推理是什么？") for i in range(8)},
        }
        _, rows = self.sync()
        self.assertFalse(any(r["field"] == "interests" for r in rows))
        self.docs["chat:0"] = self.message("我关注推理")
        cache, rows = self.sync()
        self.assertEqual(rows[0]["refs"], ["chat:0"])
        self.docs["chat:z"] = self.message("取消关注推理")
        _, rows = self.sync(cache)
        self.assertFalse(any(r["field"] == "interests" for r in rows))

    def test_incremental_brand_and_message_match_full(self):
        site = self.site
        site.owner = "owner"
        self.docs["a"] = {"activity_type": "关注的技术要素", "topic": "开发工具"}
        cache, _ = self.sync()
        old = {
            "guard": guard(site),
            "definitions": definitions(),
            "as_of": site.now.isoformat(),
            "source_index": {"a": descriptor("a", self.docs["a"])},
            "mark": 1,
        }
        from personainsight.core.config import digest

        old["articles"] = digest(site.articles)
        rows = [
            (kind, k, "unused", output_hash([]), None, False)
            for kind, rules in (("profile", PROFILES), ("observation", OBSERVATIONS))
            for k in rules
        ]
        site.visible = lambda keys: {k: self.docs[k] for k in keys}
        for key, item in [
            ("brand", {"activity_type": "订阅品牌", "brand": "科技周刊"}),
            ("chat:a", self.message("我关注推理")),
        ]:
            with self.subTest(key=key):
                self.docs[key] = item
                site.execute = Mock(side_effect=[rows, [(key,)]])
                work = Work(site, old, 2, False)
                self.assertTrue(work.partial)
                self.assertTrue(work.topic_work)
                self.assertIn("interests", work.models)
                self.assertEqual(work.docs, self.docs)
                work.models = {"interests"}
                self.assertEqual(self.sync(cache, work)[1], self.sync()[1])
                self.docs.pop(key)

    def test_overflow_batches_and_no_observation_task(self):
        self.docs = {f"chat:{i}": self.message("我持续关注推理") for i in range(23)}
        cache, rows = self.sync()
        self.assertEqual(len(rows[0]["refs"]), 23)
        self.assertEqual([len(x["follow_candidates"]) for x in self.calls], [20, 3])
        self.assertEqual(self.calls[-1]["tasks"], {})
        self.docs.pop("chat:0")
        _, updated = self.sync(cache)
        self.assertEqual(len(updated[0]["refs"]), 22)
        self.assertNotIn("chat:0", updated[0]["refs"])

    def test_no_interest_from_expired_topic_in_permanent_preference(self):
        self.docs["chat:a"] = self.message(
            "我最近关注推理，以后优先推荐工程案例。", long_term_preference=True
        )
        cache, rows = self.sync()
        self.assertEqual(len(rows), 3)
        self.site.now += timedelta(days=31)
        self.site.today = self.site.now
        _, rows = self.sync(cache)
        self.assertEqual([r["field"] for r in rows], ["preferences"])
        self.assertEqual(rows[0]["text"], "以后优先推荐工程案例")

    def test_numeric_preference_ref_keeps_only_preference_and_exception(self):
        preference = "以后推荐时优先给工程案例，但不包括广告。"
        self.assertEqual(
            preference_quote(1, "我最近关注推理，" + preference), preference
        )
        self.assertIsNone(preference_quote(1, "以后帮我持续关注推理。"))
        self.assertIsNone(preference_quote({"ref": 1, "quote": "虚构要求"}, preference))
