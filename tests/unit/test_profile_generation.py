from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from personainsight.engine.compute import version
from personainsight.engine.profiles import build
from personainsight.services.site import Site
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
            {},
            self.docs,
            {"summary_inputs": previous or {}},
            work=work,
            states=dict.fromkeys(self.docs, "active"),
            resources=self.resources,
            priority=1,
            generate=self.generate,
        )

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

    def test_missing_memory_array_aborts_publication(self):
        del self.analysis["memories"]
        with self.assertRaisesRegex(ValueError, "memories"):
            self.sync()
        self.assertEqual(self.generate.call_count, 1)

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
