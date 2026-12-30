from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from personainsight.engine.expertise import assessment
from personainsight.repositories.spark import context, split
from personainsight.workers import backlog, dispatch, policy
from personainsight.workers.spark import feed_row


class ObservationLimits(TestCase):
    def test_safe_import_round_trip(self):
        raw = {
            "title": "测试",
            "summary": "正文摘要" * 100,
            "author": "作者",
            "url": "https://example.org/a",
            "column": "栏目",
            "technical_elements": ["技术"],
            "body": "private",
            "content": "private",
        }
        text = context(5, raw)
        self.assertNotIn("private", text)
        _, row = feed_row(-1, 5, "a", "doc", text, "2026-12-01")
        for k in ("title", "summary", "author", "url", "column", "technical_elements"):
            self.assertEqual(row[k], raw[k])
        _, row = feed_row(10, 9, "a", None, "计算｜高性能计算｜成员", "2026-12-01")
        self.assertEqual(row["role"], "成员")

    def test_registration_import_round_trip(self):
        raw = {"record_id": "signup", "uni_entity_id": "event-1", "title": "推理研讨会"}
        _, feeds = split({"user_id": "42", "categories": {"报名": [raw]}})
        ((fid, _, kind, entity, key, payload),) = feeds
        self.assertEqual(kind, 12)
        category, row = feed_row(
            fid, kind, entity, key, context(kind, payload), "2026-12-01"
        )
        self.assertEqual(category, "报名")
        self.assertEqual(row["activity"], raw["title"])
        self.assertEqual(row["uni_entity_id"], "event-1")

    def test_nomination_or_material_preparation_is_not_expert_evidence(self):
        rows = [
            {"activity_type": "技术要素Owner", "element": "推理"},
            {
                "activity_type": "创新先锋",
                "subject": "推理",
                "participation": "本人开发",
                "outcome": "流程中",
            },
            {
                "activity_type": "火花奖",
                "subject": "推理",
                "participation": "技术材料撰写",
                "outcome": "获奖",
            },
        ]
        self.assertEqual(assessment("推理", rows)["assessment_type"], "insufficient")

    def test_formal_role_requires_explicit_evidence(self):
        row = {
            "activity_type": "接口专家领域",
            "domain": "数据库",
            "response": "排查问题",
        }
        self.assertEqual(assessment("数据库", [row])["assessment_type"], "insufficient")
        row["role"] = "接口专家"
        self.assertEqual(assessment("数据库", [row])["assessment_type"], "explicit")
        self.assertIsNone(assessment("推理", [row]))

    @patch.object(backlog, "_write_queue")
    def test_windows(self, write):
        p = policy.file_policy()
        key = "workspace:42"
        for counts, minutes in [
            ({1: 9}, 1440),
            ({1: 10}, 360),
            ({4: 5}, 360),
            ({3: 3, 1: 10}, 120),
            ({9: 1}, 15),
        ]:
            window = backlog.feed_window(counts)
            self.assertEqual(window, minutes)
            backlog.enqueue(
                None,
                "test",
                p,
                [(key, "extended", 4, "spark", 100, 200, "v")],
                200,
                windows={key: window},
            )
            self.assertEqual(write.call_args.args[2][0][9], 100 + minutes * 60)
        backlog.enqueue(
            None,
            "test",
            p,
            [(key, "extended", -1, "spark", 100, 200, "v")],
            200,
            windows={key: 360},
        )
        self.assertEqual(write.call_args.args[2][0][9], 200)

    @patch.object(dispatch, "limits", return_value=(1, 1, False))
    @patch.object(dispatch, "admission")
    @patch.object(dispatch, "transaction")
    def test_rolling_call_and_token_budget(self, transaction, admission, limits):
        p = policy.file_policy()
        dispatcher = dispatch.Dispatcher("test", p, None)
        self.addCleanup(dispatcher.pool.shutdown)
        job = SimpleNamespace(rank=3, init=False, run=1, calls=0)
        cursor = transaction.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [(1,), (0, 0), (1,), (1, 1), (1,), (6, 6)]
        dispatcher.reserve(job, p.model.token_budget_per_minute)
        with self.assertRaises(dispatch.DeferredCall):
            dispatcher.reserve(job, 1)
        dispatcher.token_reservations.clear()
        with self.assertRaises(dispatch.DeferredCall):
            dispatcher.reserve(job, 1)
        self.assertEqual(job.calls, 1)
