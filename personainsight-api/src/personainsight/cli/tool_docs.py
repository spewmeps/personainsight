"""Render the public contract without a database or client credentials."""

from personainsight.core.config import ROOT
from personainsight.tools.registry import INPUTS, TOOLS, WRITE


def render():
    lines = [
        "# 工具清单",
        "",
        "由 `make tools-docs` 从注册表生成。下表为 HTTP 工具。MCP 仅开放 `search_memories`、`query_user_data`、`get_profile` 和 `get_agent_state`，不接受写入。使用 tools/list 或 GET /api/v1/tools 查看当前授权的 JSON Schema。",
        "调用时使用 POST /api/v1/tools/{name}，请求体为参数对象。无参数时传 `{}`。星号表示必填参数。",
        "",
        "| 工具 | 权限 | 参数 | 用途 |",
        "|---|---|---|---|",
    ]
    for name, fn in TOOLS.items():
        params = "、".join(
            f"`{key}`" + ("＊" if field.is_required() else "")
            for key, field in INPUTS[name].model_fields.items()
        )
        permission = "显式授权写入" if name in WRITE else "只读"
        lines.append(f"| `{name}` | {permission} | {params or '无'} | {fn.__doc__} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (ROOT / "docs/api/tools.md").write_text(render())
