import argparse
import os
from unittest import TestCase
from unittest.mock import patch

from personainsight.cli import spark_sync


class W3IDSyncTests(TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(os.environ, MEM0_TENANT="test", MEM0_SOURCE_TENANT="test")
        )
        transaction = self.enterContext(patch.object(spark_sync, "transaction"))
        self.cur = transaction.return_value.__enter__.return_value
        self.execute = self.enterContext(patch.object(spark_sync.execution, "execute"))
        self.preview = self.enterContext(patch.object(spark_sync, "preview"))
        self.messages = []

    def sync(self, values, force=False):
        return spark_sync.run("", force, self.messages.append, False, w3ids=values)

    def test_batch_order_force_and_deduplication(self):
        parser = argparse.ArgumentParser()
        spark_sync.add_w3id_argument(parser)
        args = parser.parse_args(["--w3id", " B,A", "B", "--w3ids", "C"])
        self.cur.__iter__.return_value = [("A", 1), ("C", 3), ("B", 2)]
        self.execute.side_effect = lambda tenant, uid, kind, work: work(10)
        with patch.object(
            spark_sync, "sync_user", return_value={"state": "succeeded"}
        ) as sync_user:
            self.assertEqual(self.sync(args.w3ids, True), 0)
        self.assertEqual(self.cur.execute.call_args.args[1], (("B", "A", "C"),))
        self.assertEqual(
            [c.args[:4] for c in sync_user.call_args_list],
            [("test", uid, True, True) for uid in ("2", "1", "3")],
        )
        self.preview.assert_not_called()

    def test_missing_and_ambiguous_do_not_block_other_users(self):
        self.cur.__iter__.return_value = [("A", 1), ("A", 2), ("C", 3)]
        self.execute.return_value = {"state": "succeeded"}
        self.assertEqual(self.sync(["A,B,C"]), 1)
        self.execute.assert_called_once()
        self.assertEqual(self.execute.call_args.args[1], "3")
        self.assertIn("未匹配或不唯一 2", self.messages[-1])

    def test_empty_or_unknown_never_scans_all(self):
        for values in ([], [" "], ["A,,B"]):
            with self.assertRaises(ValueError):
                self.sync(values)
        with self.assertRaises(ValueError):
            spark_sync.run("42", False, self.messages.append, False, w3ids=["A"])
        self.assertEqual(self.sync(["unknown"]), 1)
        self.preview.assert_not_called()
        self.execute.assert_not_called()

    def test_busy_or_failed_returns_error_and_continues(self):
        for state in ("busy", "failed", "partial"):
            self.cur.__iter__.return_value = [("A", 1), ("B", 2)]
            self.execute.side_effect = [{"state": state}, {"state": "succeeded"}]
            self.assertEqual(self.sync(["A", "B"]), 1)
            self.assertEqual(self.execute.call_args.args[1], "2")
