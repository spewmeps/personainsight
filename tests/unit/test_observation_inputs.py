from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from personainsight.engine.profiles import SCOPES, build
from personainsight.models.registry import SOURCES
from personainsight.workers.pools import Limits, Resources
from personainsight.workers.spark import feed_row


class ObservationInputs(TestCase):
    def setUp(self):
        self.resources = self.enterContext(Resources(Limits()))
        self.site = SimpleNamespace(
            uid="42",
            now=datetime(2026, 12, 1, tzinfo=UTC),
            today=datetime(2026, 12, 1, tzinfo=UTC),
            identity_id="identity",
            get={}.get,
            visible=Mock(return_value={}),
            articles={},
        )
        self.docs = {}
        self.calls = []

    def sync(self, cache=None):
        targets = {rule.code for rule in SCOPES.values()}
        work = SimpleNamespace(
            targets=targets,
            needed=targets,
            models=set(),
            carry={},
            topic_work=False,
            preference_work=True,
            reused={("memory", "interests"): []},
            cached=Mock(return_value=None),
            record=Mock(),
        )

        def generate(prompt, payload, trace):
            self.calls.append(payload)
            result = {field: {"text": "", "refs": []} for field in payload["tasks"]}
            if "preferences" in result:
                result["memories"] = []
                result["preferences"] = {"text": "偏好工程案例", "refs": [1, 2]}
            if "experience" in result and hasattr(self, "experience"):
                result["experience"] = self.experience(payload)
            if "focus" in result:
                result["focus"] = {
                    "text": "近期关注推理优化",
                    "refs": payload["tasks"]["focus"]["allowed_refs"][:2],
                }
            return result

        return build(
            self.site,
            self.docs,
            {"summary_inputs": cache or {}},
            work=work,
            states=dict.fromkeys(self.docs, "active"),
            resources=self.resources,
            priority=1,
            generate=generate,
        )

    def test_sources_are_scoped_and_shared(self):
        self.docs = {
            code: {"activity_type": rule.name, "record_id": code}
            for code, rule in SOURCES.items()
        }
        self.docs["question"].update(role="user", consent=True, content="怎么做？")
        self.docs["share"]["format"] = "工程案例"
        self.docs["browse"]["article_id"] = "article"
        _, claims = self.sync()
        (payload,) = self.calls
        self.assertEqual(len(payload["records"]), 22)
        self.assertEqual(len(payload["tasks"]), 8)
        for field, task in payload["tasks"].items():
            refs = {payload["records"][i]["record_id"] for i in task["allowed_refs"]}
            self.assertEqual(refs, set(SCOPES[field].sources) - {"registration"})
            self.assertTrue(task["rule"])
        self.assertTrue(
            any(
                c["field"] == "技术兴趣与关注" and c["kind"] == "observation"
                for c in claims
            )
        )

    def test_single_registration_is_activity_interest(self):
        for text in ["推理研讨会", '{"title":"推理研讨会"}']:
            with self.subTest(text=text):
                category, row = feed_row(1, 12, "event-1", None, text, "2026-12-01")
                self.assertEqual(category, "报名")
                self.assertEqual(row["uni_entity_id"], "event-1")
                self.docs = {"signup": dict(row, activity_type=category)}
                _, claims = self.sync()
                self.assertFalse(self.calls)
                (observation,) = [c for c in claims if c["kind"] != "fact"]
                self.assertEqual(observation["field"], "技术兴趣与关注")
                self.assertEqual(observation["refs"], ["signup"])
                self.assertEqual(observation["topic"], "推理研讨会")
                self.assertIn("对该活动感兴趣", observation["text"])

    def test_recent_samples_and_article_details_invalidate_cache(self):
        start = datetime(2026, 12, 1, tzinfo=UTC)
        for i in range(481):
            self.docs[str(i)] = {
                "action": "view",
                "article_id": str(i),
                "occurred_at": (start + timedelta(minutes=i)).isoformat(),
            }
        context = (
            "浏览了：推理优化\n文章摘要：首行\n次行\n技术要素：推测解码\n作者：张三"
        )
        self.docs["480"].update(entity_context=context, title_at_event=context)
        self.site.articles["480"] = {
            "topics": ["推理"],
            "readers": ["42"],
            "body": "正文",
        }
        self.docs["like"] = {"action": "like", "article_id": "other"}
        cache, _ = self.sync()
        (payload,) = self.calls
        rows = list(payload["records"].values())
        self.assertEqual(
            [r["article_id"] for r in rows if r["action"] == "view"],
            [str(i) for i in range(480, 470, -1)],
        )
        self.assertEqual(len(rows), 11)
        row = payload["articles"][rows[0]["article_ref"]]
        self.assertEqual(row["summary"], "首行\n次行")
        self.assertEqual(row["author"], "张三")
        self.assertEqual(row["technical_elements"], "推测解码")
        self.assertEqual(row["topics"], ["推理"])
        self.assertNotIn("entity_context", rows[0])
        self.assertNotIn("readers", row)
        self.assertNotIn("body", row)
        self.docs["0"]["title_at_event"] = "旧文修正"
        self.sync(cache)
        self.assertEqual(len(self.calls), 1)
        self.site.articles["480"]["topics"] = ["推理优化"]
        self.sync(cache)
        self.assertEqual(len(self.calls), 2)

    def test_repeated_shares_are_not_independent(self):
        self.docs = {
            str(i): {
                "action": "share",
                "article_id": "same",
                "entity_context": "分享了：活动验证\n文章摘要：1111",
            }
            for i in range(18)
        }
        cache, _ = self.sync()
        self.assertEqual(len(self.calls[0]["records"]), 4)
        self.assertIsNone(cache["preferences"]["part"])
        self.assertFalse(cache["preferences"]["memories"])

    def test_share_without_content_cannot_support_content_preference(self):
        self.docs = {
            "share": {"action": "share", "article_id": "s"},
            "browse": {"action": "view", "article_id": "a"},
        }
        self.sync()
        payload = self.calls[0]
        refs = payload["tasks"]["content_preference"]["allowed_refs"]
        self.assertEqual([payload["records"][i]["action"] for i in refs], ["view"])

    def test_article_shared_and_only_affected_directions_recomputed(self):
        text = (
            "浏览了：优化实践(https://example.org/a)\n摘要："
            + "吞吐量测试" * 100
            + "\n作者：作者甲\n文章所属栏目：实战\n技术要素：推理"
        )
        self.docs = {
            "view": {"action": "view", "article_id": "a", "entity_context": text},
            "favorite": {
                "action": "favorite",
                "article_id": "a",
                "entity_context": text.replace("浏览了", "收藏了"),
            },
        }
        cache, _ = self.sync()
        payload = self.calls[0]
        self.assertEqual(len(payload["articles"]), 1)
        article = payload["articles"]["A1"]
        self.assertEqual(article["url"], "https://example.org/a")
        self.assertEqual(article["summary"], "吞吐量测试" * 100)
        self.assertEqual(article["column"], "实战")
        self.assertEqual(payload["source_counts"]["01"], {"active": 1, "sample": 1})
        self.assertEqual(
            {r["article_ref"] for r in payload["records"].values()}, {"A1"}
        )
        self.docs["view"]["view_count"] = 100
        self.sync(cache)
        self.assertEqual(len(self.calls), 1)
        self.docs["view"]["entity_context"] = text.replace("作者甲", "作者乙")
        self.sync(cache)
        self.assertEqual(set(self.calls[-1]["tasks"]), {"content_preference"})

    def test_expert_records_independent_of_four_record_limit(self):
        self.docs = {
            str(i): {"activity_type": "技术要素Owner", "element": f"推理优化{i}"}
            for i in range(8)
        }
        self.docs["leader"] = {
            "activity_type": "根技术领军/成员",
            "role": "领军人物",
            "root": "推理优化",
        }
        self.docs["result"] = {
            "activity_type": "创新先锋",
            "subject": "推理优化",
            "contribution": "本人实现缓存调度",
            "outcome": "吞吐提升",
        }

        def answer(payload):
            refs = payload["tasks"]["experience"]["allowed_refs"]
            return [
                {"domain": "推理优化", "text": "实现缓存调度。", "refs": refs},
                {"domain": "推理优化", "text": "用户是高级专家。", "refs": refs},
            ]

        self.experience = answer
        _, claims = self.sync()
        self.assertEqual(len(self.calls[0]["records"]), 10)
        experts = [c for c in claims if c.get("expertise")]
        self.assertEqual(len(experts), 1)
        self.assertEqual(
            experts[0]["expertise"]["expert_assessment"], "高级领域专家候选"
        )
        self.assertEqual(experts[0]["expertise"]["assessment_type"], "inferred")
        self.assertIn("推测", experts[0]["text"])
        self.docs["result"]["subject"] = "无关领域"
        _, claims = self.sync()
        self.assertEqual(
            next(
                c["expertise"]["expert_assessment"]
                for c in claims
                if c.get("expertise")
            ),
            "证据不足",
        )

    def test_each_topic_has_its_own_references(self):
        self.docs = {
            "a": {"activity_type": "技术要素Owner", "element": "调度"},
            "b": {"activity_type": "技术货架负责人", "shelf": "检索"},
            "c": {"activity_type": "所在部门", "department": "工程部"},
        }
        self.experience = lambda payload: [
            {"domain": "调度", "text": "调度方案维护", "refs": [1]},
            {"domain": "检索", "text": "检索系统实践", "refs": [2]},
            {"domain": "工程部", "text": "软件开发", "refs": [3]},
        ]
        _, claims = self.sync()
        self.assertEqual(
            [(c["topic"], c["refs"]) for c in claims if c.get("expertise")],
            [("调度", ["a"]), ("检索", ["b"])],
        )
