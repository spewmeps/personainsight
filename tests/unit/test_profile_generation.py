import json
import os
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import httpx
from personainsight.engine.compute import version
from personainsight.engine.profiles import build
from personainsight.providers.llm import ModelOutputError, generate
from personainsight.services.site import Site
from personainsight.workers.diagnostics import diagnostic
from personainsight.workers.pools import Limits, Resources


class GenerationTests(TestCase):
    def model_responses(self, outputs):
        # Exercise the real LangChain/OpenAI serialization without network access.
        self.enterContext(
            patch.dict(
                os.environ,
                LLM_BASE_URL="http://model",
                LLM_API_KEY="private",
                LLM_MODEL="test",
            )
        )
        calls = []
        responses = iter(outputs)

        def respond(request):
            self.assertEqual(str(request.url), "http://model/chat/completions")
            self.assertEqual(request.headers["authorization"], "Bearer private")
            calls.append(json.loads(request.content))
            output = next(responses)
            if isinstance(output, httpx.Response):
                return output
            choice = (
                output
                if isinstance(output, dict)
                else {
                    "message": {"role": "assistant", "content": output},
                    "finish_reason": "stop",
                }
            )
            return httpx.Response(200, json={"choices": [choice], "model": "test"})

        self.enterContext(
            patch("httpx.HTTPTransport.handle_request", side_effect=respond)
        )
        return calls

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
        self.site = SimpleNamespace(
            uid="100001",
            identity_id="profile:P01:v1",
            get={}.get,
            visible=Mock(return_value={}),
            now=datetime(2026, 12, 26, tzinfo=UTC),
        )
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
            self.site,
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
        self.site.visible.return_value = {
            self.site.identity_id: {"w3id": " Alice@Example.com "}
        }
        self.generate = generate
        calls = self.model_responses(
            ["bad json", json.dumps(self.analysis), json.dumps(self.profiles)]
        )
        batches = []

        def respond(url, **kwargs):
            batches.append((url, kwargs))
            if len(batches) == 3:
                raise TimeoutError()
            response = Mock()
            response.json.return_value = {"errors": []}
            return response

        post.side_effect = respond
        with self.assertLogs("personainsight.providers.langfuse", level="WARNING"):
            cache, claims = self.sync()
        self.assertEqual(self.sync(cache), (cache, claims))
        self.assertEqual(len(batches), 3)
        self.assertEqual(len(calls), 3)
        for call in calls:
            self.assertEqual(call["max_tokens"], 4096)
            self.assertFalse(call["enable_thinking"])
            self.assertEqual(call["temperature"], 0)
            self.assertEqual(call["response_format"], {"type": "json_object"})
        self.site.visible.assert_called_once_with([self.site.identity_id])
        for i, (url, kwargs) in enumerate(batches):
            self.assertEqual(url, "http://tracing/api/public/ingestion")
            self.assertEqual(kwargs["auth"], ("public", "secret"))
            trace, generation = [event["body"] for event in kwargs["json"]["batch"]]
            self.assertEqual(trace["userId"], "100001")
            self.assertEqual(trace["name"], "Alice@Example.com")
            self.assertEqual(
                trace["metadata"]["task"], "行为观察提取" if i < 2 else "用户画像生成"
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

    @patch.dict(
        os.environ,
        LANGFUSE_BASE_URL="http://tracing",
        LANGFUSE_PUBLIC_KEY="public",
        LANGFUSE_SECRET_KEY="secret",
    )
    @patch("httpx.post")
    def test_langfuse_full_sync_requires_w3id(self, post):
        def respond(prompt, payload, trace):
            trace.messages = [{"role": "system", "content": prompt}]
            return self.analysis if "tasks" in payload else self.profiles

        self.generate = respond
        post.return_value.json.return_value = {"errors": []}
        for identity in ({}, {"w3id": "  "}, {"w3id": "alice"}):
            with self.subTest(identity=identity):
                self.docs[self.site.identity_id] = {"uid": self.site.uid, **identity}
                post.reset_mock()
                self.sync()
                names = [
                    event["body"]["name"]
                    for call in post.call_args_list
                    for event in call.kwargs["json"].get("batch", [])
                ]
                self.assertEqual(
                    names, ["alice"] * 4 if identity.get("w3id") == "alice" else []
                )
        self.site.visible.assert_not_called()

    @patch.dict(os.environ, LANGFUSE_SECRET_KEY="")
    @patch("httpx.post")
    def test_no_reporting_without_secret(self, post):
        self.generate = generate
        calls = self.model_responses(
            [json.dumps(self.analysis), json.dumps(self.profiles)]
        )
        self.sync()
        self.assertEqual(len(calls), 2)
        post.assert_not_called()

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
        self.assertIn("str", message)
        self.assertNotIn("敏感原文", message)
        self.assertEqual(self.generate.call_count, 2)

    def test_rebind_identical_conclusions_without_second_synthesis(self):
        cache, _ = self.sync()
        self.docs["chat:replacement"] = self.docs.pop("chat:task")
        self.generate.side_effect = [self.analysis]
        _, claims = self.sync(cache)
        self.assertEqual(self.generate.call_count, 3)
        focus = next(
            c
            for c in claims
            if c["kind"] == "profile" and c["field"] == "current_focus"
        )
        self.assertEqual(focus["refs"], ["chat:replacement"])

    def test_large_extraction_output_budget(self):
        calls = self.model_responses(["{}"])
        generate("test", {"tasks": {str(i): {} for i in range(8)}})
        self.assertEqual(calls[0]["max_tokens"], 8192)

    def test_transport_failure_is_not_a_format_retry(self):
        self.generate.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.sync()
        self.assertEqual(self.generate.call_count, 1)

    def test_malformed_json_and_truncation(self):
        responses = [
            "{secret",
            {
                "finish_reason": "length",
                "message": {"role": "assistant", "content": "{}"},
            },
            {},
        ]
        self.model_responses(responses)
        for response in responses:
            trace = SimpleNamespace(output=None)
            with (
                self.subTest(response=response),
                self.assertRaises(ModelOutputError) as error,
            ):
                generate("test", {}, trace)
            if response == responses[1]:
                self.assertEqual(trace.output, "{}")
            self.assertNotIn("secret", diagnostic(error.exception))

    def test_sdk_does_not_retry_service_errors(self):
        from openai import APIStatusError

        calls = self.model_responses([httpx.Response(503, json={"error": "busy"})])
        self.generate = generate
        with self.assertRaises(APIStatusError):
            self.sync()
        self.assertEqual(len(calls), 1)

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
        self.analysis["memories"] = [5]
        self.analysis["preferences"]["refs"] = [5]
        _, claims = self.sync()
        self.assertTrue(any(item["kind"] == "memory" for item in claims))

    def test_four_profiles_use_only_changed_evidence_in_one_call(self):
        self.docs = {
            self.site.identity_id: {
                "name": "测试姓名",
                "uid": self.site.uid,
                "w3id": "private@example.com",
                "department": "平台部",
                "role": "工程师",
            }
        }
        expert = {
            "domain": "分布式推理",
            "assessment_type": "inferred",
            "expert_assessment": "高级领域专家候选",
            "verified_roles": ["技术货架负责人", "技术要素Owner"],
            "evidence_strength": "high",
            "technical_elements": ["推理"],
        }
        observations = {
            "experience": [
                {
                    "text": "负责分布式推理优化",
                    "refs": ["s", "o", "i"],
                    "expertise": expert,
                }
            ],
            "technical_interest": [{"text": "近期可能关注编译器", "refs": ["b"]}],
            "responsibility": [{"text": "负责推理平台", "refs": ["o"]}],
            "content_preference": [
                {"text": "常读工程实践", "refs": ["b"], "article_count": 5}
            ],
        }
        work = SimpleNamespace(
            targets=set(),
            needed=set(observations),
            models={"identity_expertise", "interests", "current_focus", "preferences"},
            carry={},
            topic_work=False,
            preference_work=False,
            reused={
                ("memory", "interests"): [{"text": "用户明确关注推理", "refs": ["f"]}]
            },
            cached=lambda kind, rule, token: (
                observations.get(rule.code) if kind == "observation" else None
            ),
            record=Mock(),
            index={
                k: [code, self.site.now.isoformat(), None, None]
                for k, code in {
                    "s": "shelf",
                    "o": "owner",
                    "i": "innovation",
                    "b": "browse",
                    "f": "follow_tech",
                }.items()
            },
        )

        def run(previous=None):
            return build(
                self.site,
                self.docs,
                {"summary_inputs": previous or {}},
                work=work,
                states={self.site.identity_id: "active"},
                resources=self.resources,
                priority=1,
                generate=self.generate,
            )

        self.profiles.update(
            identity_expertise={"text": "负责分布式推理优化", "refs": [2]},
            interests={"text": "明确关注推理，近期可能关注编译器", "refs": [1, 2]},
            preferences={"text": "常读工程实践", "refs": [1]},
            current_focus={"text": "负责推理平台", "refs": [1]},
        )
        self.generate.side_effect = [self.profiles]
        cache, claims = run()
        prompt, payload, _ = self.generate.call_args.args
        self.assertEqual(set(payload), work.models)
        self.assertIn("7职责与角色", prompt)
        self.assertIn("技术货架负责人", prompt)
        self.assertIn("M1明确关注", prompt)
        for private in (
            "测试姓名",
            self.site.uid,
            "private@example.com",
            self.site.identity_id,
        ):
            self.assertNotIn(private, str(payload))
        proof = payload["identity_expertise"]["evidence"]["2"]
        self.assertEqual(proof["expertise"], expert)
        self.assertIn("创新先锋", proof["sources"])
        self.assertEqual(proof["latest_at"], self.site.now.isoformat())
        self.assertEqual(payload["preferences"]["evidence"]["1"]["article_count"], 5)
        identity = next(c for c in claims if c.get("field") == "identity_expertise")
        self.assertIn("测试姓名", identity["text"])
        self.assertIn("高级领域专家候选", identity["text"])
        self.assertEqual(set(identity["refs"]), {"s", "o", "i", self.site.identity_id})
        self.assertEqual(run(cache), (cache, claims))
        self.assertEqual(self.generate.call_count, 1)

        observations["responsibility"][0]["text"] = "负责推理服务"
        self.generate.side_effect = [
            {**self.profiles, "identity_expertise": {"text": "高级专家", "refs": [3]}}
        ]
        updated, claims = run(cache)
        prompt, payload, _ = self.generate.call_args.args
        self.assertEqual(set(payload), {"identity_expertise", "current_focus"})
        self.assertNotIn("品牌订阅", prompt)
        self.assertNotIn("previous", payload["identity_expertise"])
        self.assertIsNone(updated["profiles"]["identity_expertise"]["part"])
        identity = next(c for c in claims if c.get("field") == "identity_expertise")
        self.assertEqual(identity["refs"], [self.site.identity_id])
        self.assertNotIn("高级专家", identity["text"])
        self.assertEqual(self.generate.call_count, 2)
