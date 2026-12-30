"""Driver selection must fail closed and keep data out of generated SQL."""

import os
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import psycopg2
from personainsight.repositories import database, db_driver


class DriverTests(TestCase):
    def test_default_and_invalid_driver(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIs(db_driver.driver(), psycopg2)
            os.environ["MEM0_DB_DRIVER"] = "gauss"
            with self.assertRaisesRegex(ValueError, "MEM0_DB_DRIVER"):
                database.connect()

    def test_library_directory_only_applies_to_gaussdb(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ["MEM0_GAUSSDB_LIB_DIR"] = "client/lib"
            self.assertIsNone(db_driver.gaussdb_lib_dir())
            os.environ["MEM0_DB_DRIVER"] = "gaussdb"
            self.assertEqual(db_driver.gaussdb_lib_dir(), db_driver.ROOT / "client/lib")
            del os.environ["MEM0_GAUSSDB_LIB_DIR"]
            self.assertIsNone(db_driver.gaussdb_lib_dir())

    def test_gaussdb_connect(self):
        with (
            patch.dict(
                os.environ,
                MEM0_DB_DRIVER="gaussdb",
                MEM0_DB_TIMEOUT="7",
                MEM0_DB_DSN="host=db",
            ),
            patch.object(database, "driver") as load,
        ):
            cursor = load.return_value.connect.return_value.cursor.return_value.__enter__.return_value
            cursor.fetchone.return_value = (database.DB_SCHEMA,)
            database.connect()
            load.return_value.connect.assert_called_once_with(
                "host=db",
                connect_timeout=7,
                cursor_factory=load.return_value.ClientCursor,
                prepare_threshold=None,
            )
            conn = Mock()
            self.assertIs(db_driver.atomic(conn), conn.transaction.return_value)
            conn.transaction.assert_called_once()

    def test_reject_missing_app_schema(self):
        with patch.object(database, "_open_connection") as open_db:
            conn = open_db.return_value
            cur = conn.cursor.return_value.__enter__.return_value
            cur.fetchone.return_value = ("public",)
            with (
                patch.object(database, "DB_SCHEMA", "missing"),
                self.assertRaisesRegex(RuntimeError, "MEM0_DB_SCHEMA"),
            ):
                database.connect()
            conn.close.assert_called_once()

    def test_batch_preserves_parameters(self):
        cur = Mock()
        with patch.dict(os.environ, MEM0_DB_DRIVER="gaussdb"):
            query = "INSERT INTO t VALUES %s ON DUPLICATE KEY UPDATE NOTHING"
            db_driver.execute_values(
                cur,
                query,
                iter([(1, "a'b"), (2, "百分%"), (3, "c")]),
                template="(%s,%s::jsonb)",
                page_size=2,
            )
            self.assertEqual(cur.execute.call_count, 2)
            self.assertEqual(
                cur.execute.call_args_list[0].args,
                (
                    "INSERT INTO t VALUES (%s,%s::jsonb),(%s,%s::jsonb) ON DUPLICATE KEY UPDATE NOTHING",
                    [1, "a'b", 2, "百分%"],
                ),
            )
            self.assertEqual(cur.execute.call_args.args[1], [3, "c"])
            db_driver.execute_values(cur, query, [])
            self.assertEqual(cur.execute.call_count, 2)

    def test_installed_gaussdb_is_reused_without_artifacts(self):
        vendor = Mock()
        modules = {
            "gaussdb": vendor,
            "gaussdb.types.composite": SimpleNamespace(TupleDumper=object),
        }
        db_driver._load_gaussdb.cache_clear()
        self.addCleanup(db_driver._load_gaussdb.cache_clear)
        with (
            patch.dict(os.environ, {"MEM0_DB_DRIVER": "gaussdb"}, clear=True),
            patch.dict(sys.modules, modules),
        ):
            self.assertIs(db_driver.driver(), vendor)
            self.assertIs(db_driver.driver(), vendor)
            vendor.adapters.register_dumper.assert_called_once()
            kind, dumper = vendor.adapters.register_dumper.call_args.args
            self.assertIs(kind, tuple)
            adapter = dumper()
            adapter._tx = Mock()
            adapter._tx.as_literal.side_effect = [b"1", b"'a''b'"]
            self.assertEqual(adapter.quote((1, "a'b")), b"(1,'a''b')")

    def test_missing_optional_driver(self):
        db_driver._load_gaussdb.cache_clear()
        with (
            patch.dict(os.environ, MEM0_DB_DRIVER="gaussdb"),
            patch.dict(sys.modules, {"gaussdb": None}),
            self.assertRaisesRegex(RuntimeError, "安装 gaussdb"),
        ):
            db_driver.driver()
