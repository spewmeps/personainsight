from unittest import TestCase
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from personainsight.api.application import site_profile
from personainsight.engine.knowledge import manifest_entry, metadata


class MemoryAnalysisTests(TestCase):
    @patch("personainsight.api.application.get_memory_instance")
    @patch("personainsight.services.site.Site")
    def test_only_verified_memory_and_its_evidence(self, site_cls, get_store):
        site = site_cls.return_value
        site.subject = "subject-42"
        site.version.return_value = "v1"
        claim = {
            "kind": "memory",
            "field": "interests",
            "text": "用户明确关注推理技术",
            "refs": ["a"],
            "metadata": {"knowledge_level": "memory", "status": "active"},
        }
        site.manifest.return_value = {
            "version": "v1",
            "memories": {"m": manifest_entry(claim), "p": {"kind": "profile"}},
        }
        site.visible.return_value = {"a": {"topic": "推理技术"}, "b": {}}
        row = {"id": "m", "memory": claim["text"], "metadata": metadata(claim)}
        store = get_store.return_value
        store.get_all.return_value = {"results": [row]}

        def read():
            return site_profile(MagicMock(), "extended", "42", "memory")

        result = read()
        self.assertEqual(result["memories"], {"m": claim})
        self.assertEqual(set(result["documents"]), {"a"})
        self.assertEqual(
            store.get_all.call_args.kwargs["filters"],
            {"user_id": site.subject, "knowledge_level": "memory", "status": "active"},
        )
        site.visible.return_value = {}
        with self.assertRaises(HTTPException) as error:
            read()
        self.assertEqual(error.exception.status_code, 409)
