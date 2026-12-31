"""Keep the gsql entry point, packaged DDL and configured default index in sync."""

import re
from pathlib import Path
from unittest import TestCase

from dotenv import dotenv_values
from personainsight.migrations import collection_name, ddl
from personainsight.repositories.database import SCHEMA_VERSION


class DatabaseInitTests(TestCase):
    def test_install_sql(self):
        root = Path(__file__).resolve().parents[2]
        entry = (root / "db/init.sql").read_text()
        files = re.findall(r"^\\ir ((?:core|console)/\w+\.sql)$", entry, re.MULTILINE)
        self.assertEqual(
            set(files),
            {
                str(p.relative_to(root / "db"))
                for d in ("core", "console")
                for p in (root / "db" / d).glob("*.sql")
            },
        )
        self.assertEqual(len(files), len(set(files)))
        for name in files:
            self.assertEqual(ddl(Path(name).name), (root / "db" / name).read_text())
        versions = ", ".join(f"({n})" for n in range(1, SCHEMA_VERSION + 1))
        self.assertIn(
            f"INSERT INTO spark_persona_core_schema_version(version) VALUES {versions};",
            entry,
        )
        env = dotenv_values(root / ".env.example")
        dimensions = int(env["VECTOR_DIMENSION"])
        collection = collection_name(env["EMBEDDING_MODEL"], dimensions)
        settings = dict(re.findall(r"^\\set (\w+) (\w+)$", entry, re.MULTILINE))
        self.assertEqual(settings["collection"], collection)
        self.assertEqual(settings["dimensions"], str(dimensions))
        self.assertEqual(settings["scope_index"], collection + "_scope")
        self.assertEqual(settings["bm_index"], collection + "_bm")

    def test_standalone_bundle(self):
        from scripts.database.build_init_sql import DB, build

        bundle = (DB / "init_all.sql").read_text()
        self.assertEqual(
            bundle, build(), "Run python3 scripts/database/build_init_sql.py"
        )
        self.assertNotRegex(
            bundle, r"(?m)^\\|:(collection|dimensions|scope_index|bm_index)\b"
        )
        self.assertEqual(bundle.count("CREATE TABLE "), 33)
        self.assertEqual(bundle.count(" OWNER TO mem0app;"), 31)
        self.assertNotIn("DROP TRIGGER", bundle)
        self.assertNotIn("CREATE OR REPLACE", bundle)
        self.assertEqual(bundle.count("COMMIT;"), 1)

    def test_configured_bundle(self):
        from scripts.database.build_init_sql import build

        bundle = build('"app_data"', '"app_role"', '"upstream"')
        self.assertIn('SET LOCAL search_path TO "app_data";', bundle)
        self.assertEqual(bundle.count(' OWNER TO "app_role";'), 31)
        self.assertIn("WHERE schemaname='upstream'", bundle)
        self.assertIn(
            'CREATE SCHEMA IF NOT EXISTS "upstream" AUTHORIZATION spark;', bundle
        )
        self.assertIn('GRANT USAGE ON SCHEMA "upstream" TO "app_role";', bundle)
        self.assertIn('PROCEDURE "upstream".mark_dirty', bundle)
        self.assertNotIn("mem0app", bundle)
        self.assertNotIn("spark.spark_ai_assistant", bundle)

    def test_navicat_vector_sql(self):
        from scripts.database.build_init_sql import DB, build_navicat

        sql = (DB / "09_vector_navicat.sql").read_text()
        self.assertEqual(sql, build_navicat())
        self.assertNotRegex(sql, r"(?m)^\\|:\w+")
        self.assertEqual(sql.count("CREATE TABLE "), 1)
        self.assertEqual(sql.count("CREATE INDEX "), 2)
        self.assertTrue(sql.endswith("COMMIT;\n"))
        body = sql.split("BEGIN;\n")[1].removesuffix("COMMIT;\n")
        self.assertIn(body, (DB / "init_all.sql").read_text())

    def test_service_ownership(self):
        from personainsight.migrations.spark_tables import V4_NAMES

        root = Path(__file__).resolve().parents[2] / "db"
        tables = set()
        for service in ("core", "console"):
            for path in (root / service).glob("*.sql"):
                sql = path.read_text()
                self.assertNotRegex(sql, r"(?i)\bspark\b")
                for table in re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", sql):
                    self.assertTrue(table.startswith(f"spark_persona_{service}_"))
                    self.assertNotIn(table, tables)
                    tables.add(table)
        self.assertEqual(
            tables,
            {v for k, v in V4_NAMES.items() if not k.startswith("spark_legacy_")}
            | {
                "spark_persona_core_mcp_call_log",
                "spark_persona_core_mcp_hourly",
                "spark_persona_core_source_overview",
                "spark_persona_core_memory_retrieval_daily",
            },
        )
        self.assertIn("jti uuid PRIMARY KEY", ddl("01_auth.sql"))
