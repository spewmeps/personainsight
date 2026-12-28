from unittest import TestCase
from unittest.mock import MagicMock, patch

from personainsight.workers import backlog
from personainsight.workers.diagnostics import diagnostic, schedule_step


class ScheduleDiagnosticsTests(TestCase):
    def test_failed_row_identified_without_payload(self):
        try:
            with schedule_step("扫描待同步数据"):
                backlog.enqueue(
                    None,
                    "tenant",
                    None,
                    [("private:42", "extended", 2, "local", None, 1, "secret")],
                    2.0,
                )
        except TypeError as exc:
            message = diagnostic(exc, exc.schedule_step)
        else:
            self.fail("expected invalid timestamp")
        for part in (
            "用户 ID 42",
            "extended",
            "执行时间",
            "NoneType",
            "float",
            "backlog.py",
        ):
            self.assertIn(part, message)
        self.assertNotIn("private", message)
        self.assertNotIn("secret", message)

    def test_unknown_type_error_is_redacted(self):
        self.assertNotIn("secret", diagnostic(TypeError("secret")))
        self.assertIn(
            "Decimal 和 float",
            diagnostic(
                TypeError("unsupported operand type(s) for +: 'Decimal' and 'float'")
            ),
        )

    @patch.object(backlog, "enqueue")
    def test_recovered_count(self, enqueue):
        cur = MagicMock()
        cur.__iter__.side_effect = [iter([]), iter([("key:42", 1, 2, 3)])]
        self.assertEqual(backlog.reconcile(cur, "tenant", None, 3), 1)
        self.assertEqual(enqueue.call_args.args[3][0][1], "extended")

    @patch.object(backlog, "execute_values", side_effect=RuntimeError("secret"))
    def test_batch_write_does_not_blame_one_user(self, write):
        policy = MagicMock()
        policy.scheduler.deadlines_minutes = {"P2": 10}
        rows = [
            (f"private:{uid}", "extended", 2, "local", 1, 1, "") for uid in (41, 42)
        ]
        with self.assertRaises(RuntimeError) as caught:
            backlog.enqueue(None, "tenant", policy, rows, 2)
        step = caught.exception.schedule_step
        self.assertIn("本批 2 项", step)
        self.assertIn("extended", step)
        self.assertNotIn("用户 ID", step)
