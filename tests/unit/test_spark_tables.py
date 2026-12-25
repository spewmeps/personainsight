"""The v3 rename is restricted to known application tables in a legacy schema."""

import unittest

from personainsight.migrations.spark_tables import OLD_NAMES, rename_plan


class TableRenameTests(unittest.TestCase):
    def test_upgrade_and_repeat(self):
        vector = "mem0_site_abcdef123456"
        original = set(OLD_NAMES) | {vector, vector + "_entities"}
        ignored = {
            "spark_ai_assistant_user_portrait",
            "spark_custom",
            "mem0_site_notes",
            "other",
        }
        plan = rename_plan(original | ignored)
        self.assertEqual(plan.keys(), original)
        self.assertEqual(plan["users"], "spark_admin_users")
        self.assertEqual(plan["history"], "spark_memory_history")
        self.assertEqual(plan[vector], "spark_" + vector)
        self.assertEqual(len(set(plan.values())), len(plan))
        for name in plan.values():
            self.assertRegex(name, r"^spark_[a-z0-9]+_[a-z0-9_]+$")
        self.assertEqual(rename_plan(set(plan.values()) | ignored), {})

    def test_no_unrelated_tables_or_overwrites(self):
        self.assertEqual(rename_plan({"users", "settings", "messages"}), {})
        with self.assertRaisesRegex(RuntimeError, "spark_site_docs"):
            rename_plan({"persona_migrations", "site_docs", "spark_site_docs"})

    def test_pre_versioned_schema(self):
        self.assertEqual(
            rename_plan({"site_docs", "site_revision"}),
            {"site_docs": "spark_site_docs", "site_revision": "spark_site_revision"},
        )
