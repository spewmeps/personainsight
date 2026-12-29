from datetime import datetime
from unittest import TestCase
from unittest.mock import Mock

from personainsight.api.site_data import last_updates


class SiteUpdateTests(TestCase):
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
