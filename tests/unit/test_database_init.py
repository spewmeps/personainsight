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
        files = re.findall(r"^\\ir init/(\w+\.sql)$", entry, re.MULTILINE)
        self.assertEqual(set(files), {p.name for p in (root / "db/init").glob("*.sql")})
        self.assertEqual(len(files), len(set(files)))
        for name in files:
            self.assertEqual(ddl(name), (root / "db/init" / name).read_text())
        versions = ", ".join(f"({n})" for n in range(1, SCHEMA_VERSION + 1))
        self.assertIn(
            f"INSERT INTO spark_persona_migrations(version) VALUES {versions};", entry
        )
        env = dotenv_values(root / ".env.example")
        dimensions = int(env["VECTOR_DIMENSION"])
        collection = collection_name(env["EMBEDDING_MODEL"], dimensions)
        settings = dict(re.findall(r"^\\set (\w+) (\w+)$", entry, re.MULTILINE))
        self.assertEqual(settings["collection"], collection)
        self.assertEqual(settings["dimensions"], str(dimensions))
        self.assertEqual(settings["scope_index"], collection + "_scope")
        self.assertEqual(settings["bm_index"], collection + "_bm")
