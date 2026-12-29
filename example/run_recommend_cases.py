"""从 JSON 动态加载阅读推荐用例。默认列出用例，不请求模型。"""

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_DATA = Path(__file__).resolve().parent / "datasets/deepseek"
REPORT_DIR = Path(__file__).resolve().parents[1] / ".runtime/recommendations"
DIMENSIONS = ("identity_expertise", "interests", "current_focus", "preferences")


def load_cases(directory):
    def read(name):
        return json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))

    articles, users, cases = read("articles"), read("profiles"), read("cases")
    if (
        not isinstance(articles, dict)
        or not isinstance(users, dict)
        or not isinstance(cases, list)
    ):
        raise TypeError("articles 和 profiles 须为对象，cases 须为列表")
    urls = set()
    for key, article in articles.items():
        for field in ("title", "url", "summary", "author", "department"):
            if not isinstance(article.get(field), str) or (
                field in ("title", "url", "summary") and not article[field].strip()
            ):
                raise ValueError(f"{key} 文章字段 {field} 无效")
        tags = article.get("technical_elements")
        if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
            raise ValueError(f"{key} 技术要素应为字符串列表")
        url = urlsplit(article["url"])
        if (
            url.scheme not in ("http", "https")
            or not url.hostname
            or article["url"] in urls
        ):
            raise ValueError(f"{key} 文章链接无效或重复")
        urls.add(article["url"])
    for key, user in users.items():
        fields = user["profile"]
        if set(fields) != set(DIMENSIONS) or not all(
            isinstance(value, str) and value.strip() for value in fields.values()
        ):
            raise ValueError(f"{key} 需要四个非空画像维度")
    seen = {}
    for case in cases:
        cid = case["id"]
        if not cid or cid in seen:
            raise ValueError(f"用例编号为空或重复 {cid}")
        if "compare_to" in case:
            source = seen.get(case["compare_to"])
            if (
                not source
                or not source["articles"]
                or bool(source["profile"]) == bool(case["profile"])
            ):
                raise ValueError(f"{cid} 请引用前面有文章且画像开关相反的用例")
            for key in ("scene", "column_name", "articles", "count"):
                if key in source:
                    case[key] = source[key]
        seen[cid] = case
        if (
            case["scene"] not in ("home", "column", "detail")
            or type(case["count"]) is not int
            or case["count"] <= 0
        ):
            raise ValueError(f"{cid} 场景或数量不合法")
        if case["scene"] == "home" and case["count"] > 10:
            raise ValueError(f"{cid} 首页每次最多生成 10 条推荐")
        if case["profile"] is not None and not isinstance(case["profile"], str):
            raise ValueError(f"{cid} 每条用例只能指定一个用户编号或 null")
        if case["profile"] is not None and case["profile"] not in users:
            raise ValueError(f"{cid} 画像不存在")
        if case["articles"] == "*":
            case["articles"] = list(articles)
        ids = case["articles"]
        if (
            not isinstance(ids, list)
            or len(set(ids)) != len(ids)
            or not set(ids) <= articles.keys()
        ):
            raise ValueError(f"{cid} 文章编号不存在或重复")
        if case["scene"] == "detail" and len(ids) != 1:
            raise ValueError(f"{cid} 文章详情用例必须且只能指定一篇文章")
        if not ids and not case["profile"]:
            raise ValueError(f"{cid} 缺少文章")
        if not set(case["expected"]) <= set(ids):
            raise ValueError(f"{cid} 参考文章不在候选列表中")
    return articles, users, cases


def agent_input(case, articles, users):
    user = users.get(case["profile"])
    return {
        "uid": None,
        "content": [articles[key] for key in case["articles"]],
        "scene_type": case["scene"],
        "column_name": case.get("column_name", ""),
        "count": case["count"],
        "use_profile": user is not None,
        "sample_profile": user["profile"] if user else None,
    }


def append_case(report, record, inputs):
    cards = record.get("recommendations", [])
    status = {"complete": "完成", "partial": "数量不足", "error": "失败"}[
        record["status"]
    ]
    lines = [
        f"## {record['id']} · {'有画像' if record['profile'] else '无画像'} · {record['name']}",
        "",
        f"- 执行时间　{record['started_at']} 至 {record['finished_at']}",
        f"- 耗时　{record['elapsed_ms']} ms",
        f"- 结果　{status} · {len(cards)}/{record['count']} 条",
        "",
        "### 输入",
        "",
        f"- 场景　{record['scene']}",
        f"- 画像　{record['profile'] or ''} {record['user'] or '无画像'}",
        f"- 文章顺序　{'、'.join(record['articles']) or '无文章'}",
        f"- 检查要点　{record['focus']}",
        "",
        "<details><summary>展开完整 Agent 入参（画像正文与文章内容）</summary>",
        "",
        "```json",
        json.dumps(inputs, ensure_ascii=False, indent=2),
        "```",
        "",
        "</details>",
        "",
        "### 输出",
        "",
        f"- 实际引用　{'、'.join(record.get('cited', [])) or '无'}",
        f"- 参考命中　{'、'.join(record.get('hits', [])) or '无'}",
        "",
    ]
    if "error" in record:
        lines.extend(["```text", record["error"], "```", ""])
    elif not cards:
        lines.extend(["未生成有效推荐。", ""])
    for number, card in enumerate(cards, 1):
        lines.extend(
            [
                f"**{number}. 推荐语**　{card['recommend']}",
                "",
                f"**下发问题**　{card['question']}",
                "",
            ]
        )
    with report.open("a", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


def write_output_only(path, results):
    lines = ["# 个性化阅读推荐", ""]
    for scene, title in (("home", "首页"), ("column", "栏目"), ("detail", "文章详情")):
        groups = [
            row
            for row in results
            if row["scene"] == scene and row.get("recommendations")
        ]
        if groups:
            lines.extend([f"## {title}", ""])
        for enabled, mode in ((True, "有画像"), (False, "无画像")):
            selected = [row for row in groups if bool(row["profile"]) == enabled]
            if not selected:
                continue
            lines.extend([f"### {mode}", ""])
            for row in selected:
                label = f"{row['id']} · {row['name']}"
                if enabled:
                    label += f" · {row['profile']} {row['role']}"
                lines.extend([f"#### {label}", ""])
                for number, card in enumerate(row["recommendations"], 1):
                    prefix = f"{number}. "
                    indent = " " * len(prefix)
                    recommend = " ".join(card["recommend"].splitlines())
                    question = " ".join(card["question"].splitlines())
                    lines.extend(
                        [
                            f"{prefix}**推荐语**　{recommend}",
                            "",
                            f"{indent}**下发问题**　{question}",
                            "",
                        ]
                    )
    path.write_text("\n".join(lines), encoding="utf-8")


async def execute_cases(articles, users, cases, *, report=None):
    import httpx

    if __package__:
        from .question_recommend_agent import run_question_recommend_agent
    else:
        from question_recommend_agent import run_question_recommend_agent

    results = []
    if report:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(
            f"# 个性化阅读推荐执行报告\n\n计划执行 {len(cases)} 个用例，时间采用执行机器本地时区。\n\n",
            encoding="utf-8",
        )
        output_only = report.with_name(f"{report.stem}-only{report.suffix}")
        write_output_only(output_only, results)
        print(f"完整报告 · {report.resolve()}", file=sys.stderr)
        print(f"仅输出结果 · {output_only.resolve()}", file=sys.stderr)
    batch_start = time.monotonic()
    for case in cases:
        ids = case["articles"]
        user = users.get(case["profile"])
        inputs = agent_input(case, articles, users)
        record = {**case, "user": user["name"] if user else None}
        record["role"] = user.get("role", "") if user else None
        record["started_at"] = (
            datetime.now().astimezone().isoformat(timespec="milliseconds")
        )
        start = time.monotonic()
        try:
            cards = await run_question_recommend_agent(**inputs)
        except (httpx.HTTPError, OSError, RuntimeError, TypeError, ValueError) as exc:
            record.update(status="error", error=f"{type(exc).__name__}: {exc}")
        else:
            cited = [
                key
                for key in ids
                if any(
                    f"]({articles[key]['url']})" in card["question"]
                    or f"](<{articles[key]['url']}>)" in card["question"]
                    for card in cards
                )
            ]
            record.update(
                status="complete" if len(cards) == case["count"] else "partial",
                cited=cited,
                hits=[key for key in case["expected"] if key in cited],
                recommendations=cards,
            )
        record["elapsed_ms"] = round((time.monotonic() - start) * 1000)
        record["finished_at"] = (
            datetime.now().astimezone().isoformat(timespec="milliseconds")
        )
        results.append(record)
        if report:
            append_case(report, record, inputs)
            write_output_only(output_only, results)
        print(
            f"{case['id']} {case['name']} · {record['status']} · {record['elapsed_ms']} ms",
            file=sys.stderr,
            flush=True,
        )
    if report:
        elapsed = time.monotonic() - batch_start
        with report.open("a", encoding="utf-8") as stream:
            stream.write(
                f"## 批次汇总\n\n共执行 {len(results)} 个用例，总耗时 {elapsed:.2f} 秒。\n\n"
            )
            stream.write("| 用例 | 状态 | 推荐数 | 耗时（ms） |\n|---|---|---:|---:|\n")
            for row in results:
                stream.write(
                    f"| {row['id']} | {row['status']} | {len(row.get('recommendations', []))}/{row['count']} | {row['elapsed_ms']} |\n"
                )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", help="用例编号，如 H01 C02 D03")
    parser.add_argument("--scene", choices=("home", "column", "detail"))
    parser.add_argument("--user", help="模拟画像编号，例如 U01")
    parser.add_argument(
        "--profile-mode", choices=("with", "without"), help="仅运行有画像或无画像用例"
    )
    parser.add_argument("--all", action="store_true", help="执行所有用例")
    parser.add_argument("--list", action="store_true", help="只列出所选用例")
    parser.add_argument(
        "--dry-run", action="store_true", help="查看组装后的输入，不请求模型"
    )
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    parser.add_argument(
        "--output",
        type=Path,
        help="指定 .md 时同时生成同名 -only.md，指定 .json 时仅导出 JSON",
    )
    args = parser.parse_args()
    if args.all and (args.ids or args.scene or args.user):
        parser.error("--all 不能与编号或筛选条件同时使用")
    try:
        articles, users, cases = load_cases(args.data_dir)
        if args.ids:
            lookup = {case["id"]: case for case in cases}
            cases = [lookup[key] for key in dict.fromkeys(args.ids)]
        cases = [
            case
            for case in cases
            if (not args.scene or case["scene"] == args.scene)
            and (not args.user or case["profile"] == args.user)
            and (
                not args.profile_mode
                or bool(case["profile"]) == (args.profile_mode == "with")
            )
        ]
        if not cases:
            parser.error("没有匹配的用例")
        if args.list or not (
            args.ids
            or args.scene
            or args.user
            or args.all
            or args.dry_run
            or args.profile_mode
        ):
            for case in cases:
                print(
                    case["id"],
                    case["scene"],
                    case["profile"] or "无画像",
                    case["name"],
                    sep="\t",
                )
            return 0
        if args.output and args.output.resolve() in {
            (args.data_dir / name).resolve()
            for name in ("articles.json", "profiles.json", "cases.json")
        }:
            parser.error("输出文件不能覆盖用例数据")
        report = None
        if args.output and args.output.suffix.lower() in (".md", ".markdown"):
            if args.dry_run:
                parser.error("--dry-run 仅预览输入，请使用 .json 输出")
            report = args.output
        elif (
            not args.output
            and not args.dry_run
            and (
                len(cases) > 1
                or args.all
                or args.scene
                or args.user
                or args.profile_mode
            )
        ):
            report = REPORT_DIR / f"recommend-{datetime.now():%Y%m%d-%H%M%S-%f}.md"
        if args.dry_run:
            results = [
                {
                    **case,
                    "use_profile": case["profile"] is not None,
                    "sample_profile": users.get(case["profile"], {}).get("profile"),
                    "content": [articles[key] for key in case["articles"]],
                }
                for case in cases
            ]
        else:
            results = asyncio.run(execute_cases(articles, users, cases, report=report))
        if not args.output:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        elif not report:
            output = json.dumps(results, ensure_ascii=False, indent=2)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(output + "\n", encoding="utf-8")
        return int(any(row.get("status", "complete") != "complete" for row in results))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(f"用例配置或文件错误 · {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
