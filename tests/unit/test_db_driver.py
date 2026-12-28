"""Driver selection must fail closed and keep data out of generated SQL."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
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

    def test_reject_bad_artifact_before_extraction(self):
        with (
            TemporaryDirectory() as folder,
            patch.dict(os.environ, MEM0_GAUSSDB_DRIVER_DIR=folder),
        ):
            with self.assertRaisesRegex(RuntimeError, "缺少"):
                db_driver._verified(db_driver.WHEEL)
            Path(folder, db_driver.WHEEL).write_bytes(b"invalid")
            with self.assertRaisesRegex(RuntimeError, "校验失败"):
                db_driver._verified(db_driver.WHEEL)

    def test_vendor_hashes_match_standalone_checker(self):
        sums = (
            Path(__file__).resolve().parents[2] / "scripts/database/gaussdb/SHA256SUMS"
        )
        self.assertEqual(
            db_driver.HASHES,
            {
                name: digest
                for digest, name in (
                    line.split() for line in sums.read_text().splitlines()
                )
            },
        )
