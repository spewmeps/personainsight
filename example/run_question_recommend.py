"""运行单函数阅读推荐 Agent，默认使用项目示例文章。"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

import httpx

if __package__:
    from .question_recommend_agent import run_question_recommend_agent
else:
    from question_recommend_agent import run_question_recommend_agent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uid", help="MCP 用户 ID，省略时不读取画像")
    parser.add_argument(
        "--no-profile", action="store_true", help="即使指定 UID 也跳过画像"
    )
    parser.add_argument(
        "--scene", "--scene-type", choices=["home", "column", "detail"], default="home"
    )
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--column-name", default="", help="栏目名称，例如 推理引擎")
    parser.add_argument(
        "--content",
        default=str(Path(__file__).parent / "datasets/fixtures/question_content.json"),
        help="文章列表的 JSON 文件路径或 JSON 数组，传入 [] 仅使用画像",
    )
    args = parser.parse_args()
    try:
        raw = args.content.strip()
        if not raw.startswith("["):
            raw = Path(raw).read_text(encoding="utf-8")
        result = asyncio.run(
            run_question_recommend_agent(
                uid=args.uid,
                content=json.loads(raw),
                scene_type=args.scene,
                column_name=args.column_name,
                count=args.count,
                use_profile=args.uid is not None and not args.no_profile,
            )
        )
    except (
        OSError,
        ValueError,
        TypeError,
        RuntimeError,
        httpx.HTTPError,
        ExceptionGroup,
    ) as exc:
        while isinstance(exc, ExceptionGroup):
            exc = exc.exceptions[0]
        print(f"推荐失败 · {type(exc).__name__} · {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if len(result) < args.count:
        print(f"单次生成有效推荐 {len(result)}/{args.count} 条", file=sys.stderr)
    return 0 if result else 1


if __name__ == "__main__":
    raise SystemExit(main())
