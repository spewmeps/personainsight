"""The v4 rename is restricted to known application tables in a legacy schema."""

import unittest

from personainsight.migrations.spark_tables import OLD_NAMES, V4_NAMES, rename_plan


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
        self.assertEqual(plan["users"], "spark_persona_console_auth_account")
        self.assertEqual(plan["history"], "spark_persona_core_memory_history")
        self.assertEqual(plan[vector], "spark_persona_core_memory_vector_abcdef123456")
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
            {
                "site_docs": "spark_persona_core_source_record",
                "site_revision": "spark_persona_core_source_revision",
            },
        )

    def test_v3_boundaries_and_conflicts(self):
        external = {
            "spark_ai_assistant_user_portrait",
            "spark_ai_assistant_user_portrait_feed",
        }
        vector = "spark_mem0_site_abcdef123456"
        current = set(V4_NAMES) | {vector, vector + "_entities"} | external
        plan = rename_plan(current)
        self.assertEqual(set(plan), current - external)
        self.assertEqual(
            plan[vector + "_entities"],
            "spark_persona_core_memory_vector_abcdef123456_entities",
        )
        self.assertEqual(
            sum(name.startswith("spark_persona_console_") for name in plan.values()), 2
        )
        self.assertEqual(rename_plan(set(plan.values()) | external), {})
        with self.assertRaises(RuntimeError):
            rename_plan(current | {plan[vector]})
