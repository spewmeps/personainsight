"""GaussDB 8.x catalog and parameter binding contracts without a remote instance."""

from unittest import TestCase
from unittest.mock import MagicMock, patch

from personainsight.migrations import create_vector_table
from personainsight.providers.keyword import rank_bm25
from personainsight.providers.vector_store import OpenGaussStore

TABLE = "spark_persona_core_memory_vector_17ad287165bc"


class VectorCompatibilityTests(TestCase):
    def test_gaussdb_catalog(self):
        cur = MagicMock()
        cur.fetchone.return_value = None
        cur.__iter__.return_value = [("floatvector",), ("boolvector",)]
        self.assertEqual(create_vector_table(cur, TABLE, 1536), "floatvector")
        statements = [call.args[0] for call in cur.execute.call_args_list[2:]]
        self.assertEqual(len(statements), 2)
        self.assertIn("embedding floatvector(1536) NOT NULL", statements[0])
        self.assertNotIn("storage_type", statements[0])
        self.assertIn(f"ON {TABLE}(subject,day_key)", statements[1])
        self.assertNotIn("bm25", " ".join(statements))

    def test_existing_type_and_unsupported_type(self):
        cur = MagicMock()
        cur.fetchone.return_value = ("vector",)
        self.assertEqual(create_vector_table(cur, TABLE, 1024), "vector")
        cur.execute.assert_called_once()
        cur.fetchone.return_value = None
        with self.assertRaisesRegex(RuntimeError, "floatvector"):
            create_vector_table(cur, TABLE, 1024)

    @patch("personainsight.providers.vector_store.transaction")
    def test_floatvector_store(self, transaction):
        cur = transaction.return_value.__enter__.return_value
        cur.fetchone.return_value = ("floatvector",)
        store = OpenGaussStore(TABLE, 3)
        with patch("personainsight.providers.vector_store.execute_values") as insert:
            store.insert([[1, 0, 0]], [{"data": "示例"}], ["a"])
            self.assertIn("::floatvector(3)", insert.call_args.kwargs["template"])
        store.update("a", [0, 1, 0])
        self.assertIn("embedding=%s::floatvector(3)", cur.execute.call_args.args[0])
        store.search("", [1, 0, 0], filters={"user_id": "alice"})
        sql, args = cur.execute.call_args.args
        self.assertIn("1-cosine_distance(embedding, %s::floatvector(3))", sql)
        self.assertEqual(args, ["[1.0,0.0,0.0]", "alice", 5])
        cur.__iter__.return_value = [("a", "推理优化"), ("b", "向量")]
        cur.fetchall.return_value = [("a", {"data": "推理优化"})]
        hits = store.keyword_search("推理", filters={"user_id": "alice"})
        self.assertEqual([h.id for h in hits], ["a"])
        for call in cur.execute.call_args_list[-2:]:
            self.assertIn("subject=%s", call.args[0])
            self.assertEqual(call.args[1][0], "alice")

    def test_floatvector_limits(self):
        for dimension in (0, 1, 4096, 4097):
            cur = MagicMock()
            cur.fetchone.return_value = None
            cur.__iter__.return_value = [("floatvector",)]
            if dimension in (1, 4096):
                self.assertEqual(
                    create_vector_table(cur, TABLE, dimension), "floatvector"
                )
            else:
                with self.assertRaises(ValueError):
                    create_vector_table(cur, TABLE, dimension)
                self.assertEqual(cur.execute.call_count, 2)
        with patch("personainsight.providers.vector_store.transaction") as tx:
            tx.return_value.__enter__.return_value.fetchone.return_value = (
                "floatvector",
            )
            store = OpenGaussStore(TABLE, 1)
            for values in (None, [], [None], [float("nan")], [float("inf")], [-3.5e38]):
                with self.assertRaises(ValueError):
                    store.vector(values)

    def test_keyword_order(self):
        rows = [("b", "DeepSeek 推理"), ("a", "deepseek 推理"), ("c", "向量")]
        self.assertEqual([k for k, _ in rank_bm25(rows, "DEEPSEEK", 1)], ["a"])
        self.assertEqual([k for k, _ in rank_bm25(rows, "推理", 10)], ["a", "b"])
        self.assertEqual(rank_bm25(rows, "不存在", 5), [])
