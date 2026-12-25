import os

PUBLIC = (
    "vLLM",
    "KV Cache",
    "推理优化",
    "分块预填充",
    "连续批处理",
    "首字延迟",
    "昇腾",
    "动态形状",
    "固定形状",
    "推测解码",
    "大模型推理",
    "模型评测",
    "自动化测试",
    "推理服务",
    "并发调度",
    "前缀缓存",
    "优先级队列",
    "长短请求",
    "吞吐量",
    "图编译",
    "接口回归",
    "chunked prefill",
    "TTFT",
    "mixed workload",
    "benchmark",
    "case study",
    "LLM",
    "DeepSeek",
    "OpenSearch",
    "LangGraph",
    "Mem0",
    "Hindsight",
    "RAG",
    "NPU",
    "GPU",
    "调度",
    "工程实践",
    "性能调优",
)


def tavily_key():
    key = os.getenv("TAVILY_API_KEY")
    if not key:
        raise ValueError("联网检索需要在 .env 配置 TAVILY_API_KEY")
    return key


async def tavily_search(query, max_results=5):
    import httpx

    try:
        async with httpx.AsyncClient(
            timeout=float(os.getenv("TAVILY_TIMEOUT", "25")), trust_env=False
        ) as client:
            response = await client.post(
                os.getenv("TAVILY_SEARCH_URL", "https://api.tavily.com/search"),
                headers={"Authorization": "Bearer " + tavily_key()},
                json={"query": query, "max_results": max_results},
            )
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise ValueError(
            f"Tavily 检索失败，HTTP {exc.response.status_code}，请检查密钥与额度"
        ) from exc
    except httpx.RequestError as exc:
        raise ValueError("Tavily 网络请求失败，请检查网络连接") from exc
    items = []
    seen = set()
    for row in response.json()["results"]:
        url = (row.get("url") or "").split("#")[0]
        if (
            url.startswith(("https://", "http://"))
            and url not in seen
            and row.get("title")
        ):
            seen.add(url)
            items.append(
                {"title": row["title"], "url": url, "content": row.get("content") or ""}
            )
    return {
        "route": "web",
        "source": "Tavily",
        "items": items,
        "links": [i["url"] for i in items],
    }
