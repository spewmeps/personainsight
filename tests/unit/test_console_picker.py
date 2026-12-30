from unittest import TestCase
from unittest.mock import patch

from personainsight.api import console


class UserPickerTests(TestCase):
    @patch.dict("os.environ", {"MEM0_TENANT": "tenant-a"})
    @patch.object(console, "transaction")
    @patch.object(console, "registry")
    def test_only_visible_registered_names(self, registry, transaction):
        registry.return_value = [
            (uid, uid, "extended", "subject-" + uid) for uid in ("1", "2", "3", "4")
        ] + [("1", "1", "baseline", "other")]
        scope = console.digest(["tenant-a", "extended", None])
        owners = [console.owner_id(scope, uid) for uid in ("1", "2", "3", "4")]
        cur = transaction.return_value.__enter__.return_value
        cur.__iter__.return_value = [
            (owners[0], '{"name":"张三","w3id":" A01 "}', None, None),
            (owners[1], '{"name":"李四","w3id":"B02"}', '["李四"]', None),
            (owners[2], '{"name":"王五","w3id":"C03","article_id":"x"}', None, '["x"]'),
        ]
        accounts = console.options()["accounts"]
        self.assertEqual(
            [a.get("w3id") for a in accounts], ["A01", None, None, None, None]
        )
        self.assertEqual(cur.execute.call_args.args[1], (tuple(owners),))
        self.assertEqual(
            [a.get("name") for a in accounts], ["张三", None, None, None, None]
        )

    @patch.object(console, "transaction")
    def test_blank_search_does_not_load_accounts(self, transaction):
        self.assertEqual(console.account_search(q="  "), {"accounts": []})
        transaction.assert_not_called()

    @patch.dict("os.environ", {"MEM0_TENANT": "tenant-a"})
    @patch.object(console, "transaction")
    @patch.object(console, "registry", side_effect=AssertionError("full registry"))
    def test_bounded_search_and_current_account(self, registry, transaction):
        scope = console.digest(["tenant-a", "extended", None])
        cur = transaction.return_value.__enter__.return_value
        cur.__iter__.return_value = [
            (
                console.owner_id(scope, "1"),
                '"v1"',
                '{"name":"张三","w3id":"A01"}',
                None,
                None,
            ),
            (console.owner_id(scope, "2"), '"v2"', '{"name":"张四"}', '["张四"]', None),
            (
                console.owner_id(scope, "3"),
                '"v3"',
                '{"name":"张五","article_id":"x"}',
                None,
                '["x"]',
            ),
        ]
        result = console.account_search(q="张")["accounts"]
        self.assertEqual([r["uid"] for r in result], ["1"])
        sql, args = cur.execute.call_args.args
        self.assertIn("LIMIT 10", sql)
        self.assertEqual(args[0], scope + ":%")
        cur.__iter__.return_value = cur.__iter__.return_value[:1]
        self.assertEqual(console.account_search(uid="1")["accounts"], result)
        self.assertEqual(cur.execute.call_args.args[1][0], console.owner_id(scope, "1"))
