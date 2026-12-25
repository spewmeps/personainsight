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
