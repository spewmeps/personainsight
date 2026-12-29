import json
import os
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from personainsight.engine.compute import version
from personainsight.engine.profiles import build
from personainsight.providers.llm import ModelOutputError, generate
from personainsight.services.site import Site
from personainsight.workers.diagnostics import diagnostic
from personainsight.workers.pools import Limits, Resources


class GenerationTests(TestCase):
    def test_legacy_publication_still_checks_source_and_access(self):
        state = {}
        site = SimpleNamespace(
            get=state.get,
            execute=Mock(),
            owner="owner",
            subject="subject",
            now=datetime(2026, 12, 26, tzinfo=UTC),
            articles={},
            visible=dict,
        )
        site.execute.return_value.fetchone.return_value = (1,)
        old = {"version": version(site, legacy=True), "summary_inputs": {}}
        current = {"version": version(site), "summary_inputs": {"profiles": {}}}
        self.assertNotEqual(old["version"], current["version"])
        for publication in (old, current):
            self.assertTrue(Site.publication_current(site, publication))
            for key in ("revoked", "blocked", "withdrawn"):
                state[key] = ["record"]
                self.assertFalse(Site.publication_current(site, publication))
                del state[key]
        site.execute.return_value.fetchone.return_value = (2,)
        self.assertFalse(Site.publication_current(site, old))
        self.assertFalse(Site.publication_current(site, current))

    def setUp(self):
        self.resources = self.enterContext(Resources(Limits()))
        self.docs = {
            "chat:task": {
                "message_id": "task",
                "role": "user",
                "consent": True,
                "content": "我正在做数据库选型。",
            },
            "chat:pref": {
                "message_id": "pref",
                "role": "user",
                "consent": True,
                "long_term_preference": True,
                "content": "以后优先给我工程案例。",
            },
        }
        self.analysis = {
            "current_focus": {"text": "数据库选型", "refs": [1]},
            "preferences": {"text": "偏好工程案例", "refs": [2]},
            "memories": [2, 2, 1, 999],
        }
        self.profiles = {
            "current_focus": {"text": "正在评估数据库方案", "refs": [1]},
            "preferences": {"text": "希望优先获得工程案例", "refs": [1, 2]},
        }
        self.generate = Mock(side_effect=[self.analysis, self.profiles])

    def sync(self, previous=None):
        targets = {"task", "interaction_preference"}
        work = SimpleNamespace(
            targets=targets,
            needed=targets,
            models={"current_focus", "preferences"},
            carry={},
            topic_work=False,
            preference_work=True,
            reused={("memory", "interests"): []},
            cached=Mock(return_value=None),
            record=Mock(),
        )
        return build(
            SimpleNamespace(uid="100001", get={}.get),
            self.docs,
            {"summary_inputs": previous or {}},
            work=work,
            states=dict.fromkeys(self.docs, "active"),
            resources=self.resources,
            priority=1,
            generate=self.generate,
        )

    @patch.dict(
        os.environ,
        LANGFUSE_BASE_URL="http://tracing/",
        LANGFUSE_PUBLIC_KEY="public",
        LANGFUSE_SECRET_KEY="secret",
        LLM_BASE_URL="http://model",
        LLM_MODEL="test",
        LLM_API_KEY="private",
    )
    @patch("httpx.post")
    def test_langfuse_profile_calls(self, post):
        self.generate = generate
        outputs = iter(
            ["bad json", json.dumps(self.analysis), json.dumps(self.profiles)]
        )
        calls, batches = [], []

        def respond(url, **kwargs):
            response = Mock()
            if url == "http://model/chat/completions":
                calls.append(kwargs["json"])
                response.json.return_value = {
                    "choices": [{"message": {"content": next(outputs)}}]
                }
            else:
                batches.append((url, kwargs))
                if len(batches) == 3:
                    raise TimeoutError()
                response.json.return_value = {"errors": []}
            return response

        post.side_effect = respond
        with self.assertLogs("personainsight.providers.langfuse", level="WARNING"):
            cache, claims = self.sync()
        self.assertEqual(self.sync(cache), (cache, claims))
        self.assertEqual(len(batches), 3)
        for i, (url, kwargs) in enumerate(batches):
            self.assertEqual(url, "http://tracing/api/public/ingestion")
            self.assertEqual(kwargs["auth"], ("public", "secret"))
            trace, generation = [event["body"] for event in kwargs["json"]["batch"]]
            self.assertEqual(trace["userId"], "100001")
            self.assertEqual(
                trace["name"], "100001_行为观察提取" if i < 2 else "100001_用户画像生成"
            )
            self.assertEqual(generation["name"], trace["name"])
            self.assertEqual(generation["traceId"], trace["id"])
            self.assertEqual(generation["input"], calls[i]["messages"])
            self.assertEqual(generation["metadata"]["attempt"], [1, 2, 1][i])
            self.assertEqual(generation["output"], trace["output"])
            if i == 0:
                self.assertEqual(generation["level"], "ERROR")
                self.assertEqual(generation["output"], "bad json")
            else:
                self.assertEqual(
                    json.loads(generation["output"]),
                    self.analysis if i == 1 else self.profiles,
                )

    @patch.dict(os.environ, LANGFUSE_SECRET_KEY="")
    @patch("httpx.post")
    @patch("personainsight.providers.llm.endpoint")
    def test_no_reporting_without_secret(self, endpoint, post):
        self.generate = generate
        post.return_value.json.side_effect = [
            {"choices": [{"message": {"content": json.dumps(result)}}]}
            for result in (self.analysis, self.profiles)
        ]
        self.sync()
        self.assertEqual(post.call_count, 2)

    def test_batched_generation_and_cache(self):
        cache, claims = self.sync()
        self.assertEqual(self.generate.call_count, 2)
        second = self.generate.call_args.args[1]
        self.assertEqual(set(second), {"preferences", "current_focus"})
        self.assertEqual(len(second["preferences"]["evidence"]), 2)
        memories = [item for item in claims if item["kind"] == "memory"]
        self.assertEqual(len(memories), 1)
        self.assertEqual(memories[0]["text"], self.docs["chat:pref"]["content"])
        self.assertEqual(
            {
                item["field"]: item["refs"]
                for item in claims
                if item["kind"] == "profile"
            },
            {"preferences": ["chat:pref"], "current_focus": ["chat:task"]},
        )
        self.assertEqual(self.sync(cache), (cache, claims))
        self.docs["chat:task"]["content"] += "还没决定。"
        self.generate.side_effect = [self.analysis]
        self.sync(cache)
        self.assertEqual(self.generate.call_count, 3)

    def test_reject_cross_scope_and_unknown_evidence(self):
        self.analysis["current_focus"]["refs"] = [2]
        self.profiles["preferences"]["refs"] = [3]
        _, claims = self.sync()
        self.assertEqual(set(self.generate.call_args.args[1]), {"preferences"})
        self.assertFalse(any(item["kind"] == "profile" for item in claims))

    def test_repair_missing_field_and_invalid_synthesis(self):
        self.generate.side_effect = [
            {"preferences": None, "private": "敏感原文"},
            self.analysis,
            {"current_focus": {"text": "错", "refs": None}},
            self.profiles,
        ]
        cache, _ = self.sync()
        self.assertEqual(self.generate.call_count, 4)
        self.assertTrue(cache["profiles"]["preferences"]["part"])
        for i in (1, 3):
            prompt = self.generate.call_args_list[i].args[0]
            self.assertIn("上次输出有误", prompt)
            self.assertNotIn("敏感原文", prompt)
            self.assertIn("current_focus", prompt)
            self.assertIn("preferences", prompt)

    def test_invalid_model_output_is_bounded_and_redacted(self):
        self.generate.side_effect = [{}, {"current_focus": ["敏感原文"]}]
        with self.assertRaises(ModelOutputError) as error:
            self.sync()
        message = diagnostic(error.exception, "来源读取或发布")
        self.assertIn("画像模型输出", message)
        self.assertIn("current_focus", message)
        self.assertIn("list", message)
        self.assertNotIn("敏感原文", message)
        self.assertEqual(self.generate.call_count, 2)

    def test_transport_failure_is_not_a_format_retry(self):
        self.generate.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.sync()
        self.assertEqual(self.generate.call_count, 1)

    @patch("personainsight.providers.llm.endpoint")
    @patch("personainsight.providers.llm.httpx.post")
    def test_malformed_json_and_truncation(self, post, endpoint):
        for choice in (
            {"message": {"content": "{secret"}},
            {"finish_reason": "length"},
            {},
        ):
            post.return_value.json.return_value = {"choices": [choice]}
            with self.assertRaises(ModelOutputError) as error:
                generate("test", {})
            self.assertNotIn("secret", diagnostic(error.exception))

    def test_missing_memory_array_aborts_publication(self):
        del self.analysis["memories"]
        self.generate.side_effect = [self.analysis, self.analysis]
        with self.assertRaisesRegex(ValueError, "memories"):
            self.sync()
        self.assertEqual(self.generate.call_count, 2)

    def test_missing_memory_array_without_candidates(self):
        del self.docs["chat:pref"]
        del self.analysis["memories"]
        self.analysis["preferences"] = {"text": "", "refs": []}
        cache, claims = self.sync()
        self.assertEqual(cache["preferences"]["memories"], [])
        self.assertTrue(any(item["kind"] == "fact" for item in claims))
        self.assertFalse(any(item["kind"] == "memory" for item in claims))

    def test_previous_profile_requires_all_original_evidence(self):
        cache, _ = self.sync()
        self.docs["chat:another"] = {
            **self.docs["chat:pref"],
            "message_id": "another",
            "content": "以后每次提供链接。",
        }
        self.analysis["memories"] = [2, 3]
        self.generate.side_effect = [self.analysis, self.profiles]
        updated, _ = self.sync(cache)
        request = self.generate.call_args.args[1]
        self.assertEqual(set(request), {"preferences"})
        self.assertEqual(request["preferences"]["previous"], "希望优先获得工程案例")
        del self.docs["chat:another"]
        self.analysis["memories"] = [2]
        self.generate.side_effect = [self.analysis, self.profiles]
        self.sync(updated)
        self.assertNotIn("previous", self.generate.call_args.args[1]["preferences"])

    def test_withdrawal_clears_derived_data(self):
        cache, _ = self.sync()
        del self.docs["chat:pref"]
        self.generate.side_effect = [
            {"preferences": {"text": "", "refs": []}, "memories": []}
        ]
        updated, claims = self.sync(cache)
        self.assertNotIn("preferences", updated["profiles"])
        self.assertFalse(any("chat:pref" in item["refs"] for item in claims))
        self.docs.clear()
        self.assertFalse(self.sync(updated)[1])

    def test_long_term_preference_survives_recent_questions(self):
        for index in range(9):
            self.docs[f"chat:turn{index}"] = {
                **self.docs["chat:task"],
                "message_id": str(index),
            }
        self.analysis["memories"] = [9]
        self.analysis["preferences"]["refs"] = [9]
        _, claims = self.sync()
        self.assertTrue(any(item["kind"] == "memory" for item in claims))
