"""Offline checks for the DeepSeek reading recommendation suite."""

import asyncio
import json
import os
import re
import sys
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import httpx

from example.run_recommend_cases import DEFAULT_DATA, execute_cases, load_cases, main


class RecommendationPromptTests(TestCase):
    def test_home_exploration_quota(self):
        from example.question_recommend_agent import build_system_prompt

        profile = {"current_focus": "推理优化"}
        mixed = build_system_prompt("home", profile, [{"title": "推理实测"}])
        self.assertIn("前4条每条用一篇", mixed)
        self.assertIn("最后1条为仅画像探索", mixed)
        exploration = build_system_prompt("home", profile, [], count=3)
        self.assertIn("最后3条为仅画像探索", exploration)
        self.assertNotIn("title_groups", exploration)

    def test_missing_article_metadata(self):
        from example.question_recommend_agent import build_system_prompt

        sources = [{"title": "部署实践"}]
        column = build_system_prompt("column", None, sources)
        self.assertIn("文章本身 100%（约5条）", column)
        self.assertIn("禁止推断部门", column)
        detail = build_system_prompt("detail", None, sources)
        self.assertIn("实践复用：", detail)
        self.assertNotIn("作者追踪：", detail)

    def test_retry_keeps_scene_and_reading_style(self):
        from example.question_recommend_agent import build_retry_prompt

        detail = build_retry_prompt("detail", has_profile=False, has_articles=True)
        self.assertIn("详情读者已经点开", detail)
        self.assertIn("《完整原题》", detail)
        exploration = build_retry_prompt("home", has_profile=True, has_articles=False)
        self.assertIn("仅画像探索，没有文章", exploration)
        self.assertNotIn("《完整原题》", exploration)


class RecommendationCasesTests(TestCase):
    def test_invitation_phrases(self):
        from example.question_recommend_agent import INVITE_WORDS

        for phrase in (
            "想了解", "要不要看看", "不妨看看", "你可能感兴趣", "值得关注",
            "推荐你阅读", "有哪些值得借鉴", "有哪些新进展", "有哪些启发",
            "帮你梳理", "带你了解", "结合你的工作", "帮你对比",
        ):
            with self.subTest(phrase=phrase):
                self.assertRegex(phrase, INVITE_WORDS)

    def test_all_cases_through_agent(self):
        articles, users, cases = load_cases(DEFAULT_DATA)
        self.assertEqual((len(articles), len(users), len(cases)), (10, 5, 30))
        variants = {}
        for case in cases:
            if case["articles"]:
                key = (
                    case["scene"],
                    case.get("column_name"),
                    tuple(case["articles"]),
                    case["count"],
                )
                variants.setdefault(key, set()).add(bool(case["profile"]))
        self.assertEqual(len(variants), 12)
        self.assertTrue(all(modes == {True, False} for modes in variants.values()))
        for scene in ("home", "column", "detail"):
            self.assertEqual(
                {
                    case["profile"]
                    for case in cases
                    if case["scene"] == scene and case["profile"]
                },
                set(users),
            )
        requests = []

        async def post(client, url, *, headers, json):
            messages = json["messages"]
            payload = decode(messages[1]["content"])
            self.assertIn("含书名共20～40字", messages[0]["content"])
            self.assertIn("帮你对比", messages[0]["content"])
            if "待修改" in payload:
                self.assertFalse(payload["原始输入"]["profile"])
                self.assertEqual(len(payload["已选推荐语"]), 2)
                self.assertEqual(len(payload["待修改"]), 3)
                edits = []
                for item in payload["待修改"]:
                    self.assertIn("陈述式分享", item["问题"])
                    card = item["原稿"]
                    edits.append({**card, "recommend": card["recommend"].replace("？", "。")})
                return httpx.Response(200, request=httpx.Request("POST", url),
                                      json={"choices": [{"message": {"content": encode(edits)}}]})
            prompt = messages[0]["content"]
            self.assertEqual("以陈述和邀请为主" in prompt, not payload["profile"])
            if not payload["profile"]:
                self.assertNotIn("直接问具体技术问题", prompt)
                self.assertIn("每条最多一问", prompt)
                self.assertIn({
                    "home": "首页优先挑不同文章",
                    "column": "栏目从共同话题出发",
                    "detail": "读者已打开文章",
                }[payload["scene_type"]], prompt)
            requests.append(payload)
            keys = {"scene_type", "profile", "content"}
            if payload["content"]:
                keys.add("title_groups")
            if payload["scene_type"] == "column":
                keys.add("column_name")
                self.assertTrue(payload["column_name"])
            if payload["profile"]:
                keys.add("followed_authors")
                if (
                    payload["scene_type"] == "detail"
                    and payload["content"][0]["technical_elements"]
                ):
                    keys.add("tracking_topic")
                    self.assertIn(
                        payload["tracking_topic"],
                        payload["content"][0]["technical_elements"],
                    )
            self.assertEqual(set(payload), keys)
            title = payload["content"][0]["title"] if payload["content"] else ""
            words = re.findall(r"[A-Za-z0-9]+(?:[.'][A-Za-z0-9]+)*|[^\W_]", title)
            prefix = "《" + " ".join(words[:5]) + "...》" if title else ""
            ref = f"《{title}》" if title else ""
            leads = ["要不要看看", "想了解", "我来帮你梳理", "不妨了解", "一起读读"]
            rows = [
                {
                    "recommend": f"{leads[num]}{prefix}第{num}组测试里怎样兼顾推理吞吐与延迟？",
                    "question": f"请分析{ref}第{num}组测试的瓶颈。",
                }
                for num in range(5)
            ]
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "choices": [
                        {"message": {"content": encode({"recommendations": rows})}}
                    ]
                },
            )

        encode, decode = json.dumps, json.loads
        with (
            patch.dict(
                os.environ,
                QUESTION_MODEL="offline",
                QUESTION_BASE_URL="https://model.invalid/v1",
                QUESTION_API_KEY="offline",
            ),
            patch(
                "example.question_recommend_agent.streamable_http_client",
                side_effect=AssertionError("unexpected MCP"),
            ),
            patch.object(httpx.AsyncClient, "post", post),
            patch("sys.stderr", new_callable=StringIO),
        ):
            results = asyncio.run(execute_cases(articles, users, cases))
        for payload, case, result in zip(requests, cases, results, strict=True):
            self.assertEqual(result["status"], "complete")
            self.assertEqual(len(result["recommendations"]), 5)
            for card in result["recommendations"]:
                self.assertNotIn("https://", card["recommend"])
                if not case["articles"]:
                    self.assertNotIn("https://", card["question"])
                else:
                    title = payload["content"][0]["title"]
                    url = articles[result["cited"][0]]["url"]
                    self.assertIn(f"[《{title}》]({url})", card["question"])
            if not case["profile"]:
                self.assertEqual(sum("？" in card["recommend"] for card in result["recommendations"]), 2)
            expected = users.get(case["profile"], {}).get("profile", {}).copy()
            if expected:
                for index, names in payload["followed_authors"].items():
                    for name in names:
                        self.assertIn(name, expected["interests"])
                        self.assertIn(
                            name, payload["content"][int(index) - 1]["author"]
                        )
                expected["interests"] = re.sub(
                    "关注专家：[^。]*。", "", expected["interests"]
                )
            self.assertEqual(payload["profile"], expected)
            titles = [item["title"] for item in payload["content"]]
            original = [articles[key]["title"] for key in case["articles"]]
            if case["scene"] == "home" and case["profile"]:
                self.assertCountEqual(titles, original)
            else:
                self.assertEqual(titles, original)
            if case["scene"] == "detail":
                self.assertEqual(len(payload["content"]), 1)
                self.assertEqual(case["articles"], case["expected"])
            self.assertEqual(
                result["cited"],
                [case["articles"][original.index(titles[0])]] if titles else [],
            )
            self.assertEqual(
                result["hits"],
                [key for key in result["cited"] if key in case["expected"]],
            )

    def test_detail_requires_one_article(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            for name in ("articles.json", "profiles.json"):
                (directory / name).write_bytes((DEFAULT_DATA / name).read_bytes())
            cases = json.loads((DEFAULT_DATA / "cases.json").read_text(encoding="utf-8"))
            case = next(row for row in cases if row.get("scene") == "detail")
            for ids in ([], ["A02", "A05"], "*"):
                with self.subTest(ids=ids):
                    case["articles"] = ids
                    (directory / "cases.json").write_text(json.dumps([case]), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "只能指定一篇"):
                        load_cases(directory)

    def test_selection_and_reload(self):
        with (
            TemporaryDirectory() as temp,
            patch("sys.stdout", new_callable=StringIO) as output,
        ):
            directory = Path(temp)
            for path in DEFAULT_DATA.glob("*.json"):
                (directory / path.name).write_bytes(path.read_bytes())

            def preview(*args):
                output.seek(0)
                output.truncate()
                with patch.object(
                    sys, "argv", ["cases", "--data-dir", temp, "--dry-run", *args]
                ):
                    self.assertEqual(main(), 0)
                return json.loads(output.getvalue())

            self.assertEqual(
                [row["id"] for row in preview("D03", "D05")], ["D03", "D05"]
            )
            self.assertEqual(len(preview("--scene", "column")), 12)
            self.assertEqual(len(preview("--all")), 30)
            for mode, count in [("with", 18), ("without", 12)]:
                selected = preview("--all", "--profile-mode", mode)
                self.assertEqual(len(selected), count)
                self.assertEqual(
                    {case["scene"] for case in selected}, {"home", "column", "detail"}
                )
                for case in selected:
                    self.assertEqual(case["use_profile"], mode == "with")
                    self.assertEqual(bool(case["sample_profile"]), mode == "with")
            self.assertEqual(
                preview("--scene", "home", "--user", "U01")[0]["id"], "H01"
            )
            path = directory / "cases.json"
            rows = json.loads(path.read_text())
            for key, value, message in (
                ("count", 11, "首页每次最多"),
                ("profile", ["U01", "U02"], "一个用户编号"),
            ):
                path.write_text(json.dumps([{**rows[0], key: value}]))
                with self.assertRaisesRegex(ValueError, message):
                    load_cases(directory)
            rows[0]["count"] = 7
            path.write_text(json.dumps(rows))
            self.assertEqual(preview("H01")[0]["count"], 7)
            self.assertEqual(preview("H00")[0]["count"], 7)
            rows[0]["articles"] = ["A99"]
            path.write_text(json.dumps(rows))
            with self.assertRaises(ValueError):
                load_cases(directory)

    def test_batch_markdown_report(self):
        card = {"recommend": "推理如何提速？", "question": "请比较两种优化方式。"}
        with (
            TemporaryDirectory() as temp,
            patch("example.run_recommend_cases.REPORT_DIR", Path(temp)),
            patch.object(sys, "argv", ["cases", "D03", "D05", "H06", "D03-N"]),
            patch("sys.stdout", new_callable=StringIO) as output,
            patch("sys.stderr", new_callable=StringIO),
            patch(
                "example.question_recommend_agent.run_question_recommend_agent",
                side_effect=[[card] * 5, ValueError("模拟错误"), [card], [card] * 5],
            ) as agent,
        ):
            self.assertEqual(main(), 1)
            (report,) = Path(temp).glob("*-only.md")
            concise = report.read_text(encoding="utf-8")
            self.assertLess(concise.index("## 首页"), concise.index("## 文章详情"))
            self.assertEqual(concise.count("1. **推荐语**"), 3)
            self.assertEqual(concise.count("### 有画像"), 2)
            self.assertEqual(concise.count("### 无画像"), 1)
            self.assertEqual(concise.count(card["question"]), 11)
            self.assertIn("#### H06 · 无文章，仅画像探索 · U04 Agent 应用开发工程师", concise)
            self.assertIn("#### D03-N · DeepInfer 通用阅读", concise)
            for excluded in (
                "## 栏目",
                "模拟错误",
                "## 输入",
                "执行时间",
                "批次汇总",
            ):
                self.assertNotIn(excluded, concise)
            report = report.with_name(report.name.removesuffix("-only.md") + ".md")
            text = report.read_text(encoding="utf-8")
            rows = json.loads(output.getvalue())
            self.assertEqual(
                [row["status"] for row in rows],
                ["complete", "error", "partial", "complete"],
            )
            for row, call in zip(rows, agent.call_args_list, strict=True):
                self.assertIn(f"## {row['id']} ·", text)
                self.assertIn(
                    json.dumps(call.kwargs, ensure_ascii=False, indent=2), text
                )
                self.assertIn(row["started_at"], text)
                self.assertIn(row["finished_at"], text)
                self.assertIn(f"{row['elapsed_ms']} ms", text)
            for value in (*card.values(), "模拟错误", "批次汇总"):
                self.assertIn(value, text)

    def test_home_report_restarts_numbering_per_user(self):
        from example.run_recommend_cases import write_output_only

        _, users, cases = load_cases(DEFAULT_DATA)
        rows = [
            dict(case, role=users[case["profile"]]["role"],
                 recommendations=[{"recommend": "推荐", "question": "问题"}] * 5)
            for case in cases if case["id"] in ("H01", "H02")
        ]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "only.md"
            write_output_only(path, rows)
            report = path.read_text(encoding="utf-8")
        self.assertEqual(report.count("1. **推荐语**"), 2)
        self.assertNotIn("6. **推荐语**", report)
        self.assertIn("U01 AI 系统架构师", report)
        self.assertIn("U02 高级推理工程师", report)

    def test_explicit_output_formats(self):
        with (
            TemporaryDirectory() as temp,
            patch(
                "example.question_recommend_agent.run_question_recommend_agent",
                return_value=[],
            ),
            patch("sys.stderr", new_callable=StringIO),
        ):
            for suffix in ("md", "json"):
                path = Path(temp) / "reports" / f"report.{suffix}"
                with patch.object(sys, "argv", ["cases", "H06", "--output", str(path)]):
                    self.assertEqual(main(), 1)
                text = path.read_text(encoding="utf-8")
                if suffix == "md":
                    self.assertIn("## H06", text)
                    self.assertEqual(
                        path.with_name("report-only.md").read_text().strip(),
                        "# 个性化阅读推荐",
                    )
                else:
                    self.assertEqual(json.loads(text)[0]["id"], "H06")

    def test_batch_continues_after_failure(self):
        articles, users, cases = load_cases(DEFAULT_DATA)
        with (
            patch(
                "example.question_recommend_agent.run_question_recommend_agent",
                side_effect=[ValueError("invalid response"), []],
            ),
            patch("sys.stderr", new_callable=StringIO),
        ):
            results = asyncio.run(execute_cases(articles, users, cases[:2]))
        self.assertEqual([record["status"] for record in results], ["error", "partial"])
