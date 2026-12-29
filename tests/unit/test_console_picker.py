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
