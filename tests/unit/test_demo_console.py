from unittest import TestCase

from example.console import Console


class DemoConsoleTests(TestCase):
    def test_stats_after_answer_with_color(self):
        output = []
        console = Console(output.append, color="always")
        console.event("调用统计", "检索 1 轮")
        console.event("耗时", "总耗时 2 秒")
        self.assertEqual(output[0], "\033[96m【调用统计】检索 1 轮\n\033[0m")
        self.assertIn("【耗时】总耗时 2 秒", output[1])

    def test_unknown_stage_falls_back_to_plain_text(self):
        output = []
        Console(output.append, color="always").event("新阶段", "完成")
        self.assertEqual(output, ["【新阶段】完成\n"])
