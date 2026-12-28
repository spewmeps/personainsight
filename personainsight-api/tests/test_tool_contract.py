"""Production-only tests. This suite does not load the Demo package."""

from unittest import TestCase
from unittest.mock import Mock

from personainsight.engine.knowledge import manifest_entry, metadata
from personainsight.tools.memory import get_memory
from personainsight.tools.registry import INPUTS, READ, TOOLS, WRITE


class ContractTests(TestCase):
    def test_public_parameters(self):
        self.assertTrue(READ.isdisjoint(WRITE))
        self.assertEqual(READ | WRITE, set(TOOLS))
        for schema in INPUTS.values():
            self.assertFalse(schema.model_json_schema()["additionalProperties"])
            self.assertTrue(
                {"user", "user_id", "tenant", "dataset", "site"}.isdisjoint(
                    schema.model_fields
                )
            )

    def test_lookup_checks_subject_and_evidence(self):
        claim = {
            "kind": "memory",
            "field": "preferences",
            "text": "简洁",
            "refs": ["chat:s:1"],
            "metadata": {},
        }
        site = Mock(subject="subject")
        site.manifest.return_value = {
            "version": "v1",
            "memories": {"m": manifest_entry(claim)},
        }
        row = {
            "id": "m",
            "memory": "简洁",
            "metadata": metadata(claim),
            "user_id": "subject",
        }
        site.engine.lookup.return_value = [row]
        site.visible.return_value = {"chat:s:1": {}}
        self.assertEqual(get_memory(site, "m")["text"], "简洁")
        row["user_id"] = "other"
        with self.assertRaises(ValueError):
            get_memory(site, "m")
        row["user_id"] = "subject"
        site.visible.return_value = {}
        with self.assertRaises(ValueError):
            get_memory(site, "m")

    def test_exact_lookup_is_scoped_and_versioned(self):
        from personainsight.tools.retrieval import query_user_data

        claim = {
            "kind": "memory",
            "field": "preferences",
            "text": "简洁",
            "refs": ["s1"],
            "metadata": {"knowledge_level": "memory"},
        }
        site = Mock(subject="one")
        pub = {"version": "v1", "memories": {"m": manifest_entry(claim)}}
        site.manifest.return_value = pub
        site.visible.return_value = {"s1": {"content": "source"}}
        row = {
            "id": "m",
            "memory": "简洁",
            "metadata": metadata(claim),
            "user_id": "one",
        }
        site.engine.lookup.return_value = [row]

        def lookup(mid, **options):
            args = INPUTS["query_user_data"](filters={"memory_id": mid}, **options)
            return query_user_data(site, **dict(args))

        self.assertEqual(lookup("other")["items"], [])
        site.engine.lookup.assert_not_called()
        item = lookup("m", fields=["text", "sources"], expand_sources=True)["items"][0]
        self.assertEqual(item, {"text": "简洁", "sources": site.visible.return_value})
        with self.assertRaises(ValueError):
            lookup("m", cursor=[1, "x"])
        row["user_id"] = "other"
        with self.assertRaises(RuntimeError):
            lookup("m")
        row["user_id"] = "one"
        site.visible.return_value = {}
        with self.assertRaises(RuntimeError):
            lookup("m")
        site.visible.return_value = {"s1": {}}
        site.manifest.side_effect = [pub, {**pub, "version": "v2"}]
        with self.assertRaisesRegex(RuntimeError, "来源发生变化"):
            lookup("m")

    def test_identity_and_semantic_lookup_cannot_be_overridden(self):
        for name in ("query_user_data", "search_memories"):
            for key in ("uid", "user_id", "tenant", "dataset"):
                with self.assertRaises(ValueError):
                    INPUTS[name](
                        filters={key: "100001"},
                        **({"query": "q"} if name == "search_memories" else {}),
                    )
        with self.assertRaises(ValueError):
            INPUTS["search_memories"](filters={"memory_id": "m"}, query="q")
