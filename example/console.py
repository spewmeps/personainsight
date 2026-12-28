"""Render observable Agent events separately from the streamed answer."""

import json
import os
import re
import sys

from personainsight.engine.observations import MODELS

COLORS = {
    "问题": "1;97",
    "执行": "96",
    "耗时": "96",
    "调用统计": "96",
    "调用工具": "1;93",
    "自动召回": "93",
    "查询": "93",
    "中间结果": "94",
    "送入模型": "95",
    "最终回答": "92",
    "出处": "96",
    "失败": "91",
}
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def terminal(text):
    print(text, end="", flush=True)


def params(values):
    return "  ".join(f"{k}={v}" for k, v in values.items()) or "无参数"


class Console:
    def __init__(self, write, color="auto", details=False, *, started_at=None):
        self.started_at = started_at
        self.write = write
        self.details = details
        self.color = color == "always" or (
            color == "auto"
            and write is terminal
            and sys.stdout.isatty()
            and "NO_COLOR" not in os.environ
            and os.getenv("TERM") != "dumb"
        )

    def __call__(self, text, stage="最终回答"):
        if not self.write:
            return
        text = CONTROL.sub("", text)
        if self.color and (code := COLORS.get(stage)):
            text = f"\033[{code}m{text}\033[0m"
        self.write(text)

    def event(self, stage, text):
        self(f"【{stage}】{text}\n", stage)

    def profiles(self, fields):
        names = [MODELS[key][0] if key in MODELS else key for key in fields]
        self.event("送入模型", f"选用 {len(names)} 份画像 · " + "、".join(names))

    def context(self, name, content):
        if not self.write:
            return
        data = json.loads(content) if isinstance(content, str) else content
        summary = (
            "、".join(f"[{r['id']}] {r['title']}" for r in data) or "没有匹配的文章"
        )
        if self.details:
            summary += "\n" + json.dumps(data, ensure_ascii=False, indent=2)
        self.event("送入模型", f"{name} · {summary}")

    def result(self, name, data, ms, number):
        if not self.write:
            return
        rows = data.get("items", data)
        lines = [f"#{number} {name} · {len(rows)} 项 · {ms} ms"]
        if name == "query_user_data" and "count" in data:
            lines.append(
                f"  匹配 {data['count']} 条"
                + (f" · {data['articles']} 篇文章" if "articles" in data else "")
            )
        if "groups" in data:
            lines.append(f"  {data['group_by']} 分组 · {len(data['groups'])} 组")
        if "periods" in data:
            lines.append(f"  {len(data['periods'])} 个时间段")
        if (
            name == "search_memories"
            and rows
            and rows[0].get("temporal", {}).get("candidate_limit")
        ):
            lines.append("  时间排序基于 Mem0 前 2000 个候选，建议缩小日期或来源范围")
        for i, row in enumerate(rows, 1):
            if name == "tavily_search":
                lines.append(
                    f"  [{i}] {row['title']}  {row.get('url', '')}\n    {row.get('content', '')}"
                )
            else:
                lines.append(
                    f"  {i}. {row.get('kind', '记录')} · {row.get('field', '')} · {len(row.get('refs', []))} 条证据\n    {row.get('text', '')}"
                )
                if "temporal" in row and "score" in row:
                    t = row["temporal"]
                    age = (
                        f"{t['age_days']} 天前"
                        if t["age_days"] is not None
                        else "无日期"
                    )
                    lines.append(
                        f"    {t['mode']} · {age} · 原分 {t['base_score']:.4f} × {t['factor']:.4f} × {t.get('behavior_weight', 1):g} = {row['score']:.4f}"
                    )
                lines.extend(
                    f"    原话 [{k}] {v}" for k, v in row.get("quotes", {}).items()
                )
        if self.details:
            lines.append(json.dumps(data, ensure_ascii=False, indent=2))
        self.event("中间结果", "\n".join(lines))
