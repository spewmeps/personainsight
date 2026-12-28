"""LangGraph workflow for personalized reading recommendations."""

import json
import time
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .agent import articles_from, recommend


class ReadingState(TypedDict, total=False):
    question: str
    context: dict
    result: dict


async def run_reading_guide(run, path, timeout):
    timing = {}

    async def read_profile(state: ReadingState):
        started = time.monotonic()
        fields = await guide_profile(run)
        timing["retrieval"] = round((time.monotonic() - started) * 1000)
        return {
            "context": {"question": state["question"], "user_profile_context": fields}
        }

    async def guide_node(state: ReadingState):
        run.phase = "guide"
        started = time.monotonic()
        result = await generate_guide(run, path, timeout, state["context"])
        timing["generation"] = round((time.monotonic() - started) * 1000)
        return {"result": result}

    graph = StateGraph(ReadingState)
    graph.add_node("prepare", run.prepare)
    graph.add_node("read_profile", read_profile)
    graph.add_node("guide_node", guide_node)
    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "read_profile")
    graph.add_edge("read_profile", "guide_node")
    graph.add_edge("guide_node", END)

    final = await graph.compile().ainvoke({"question": run.q})
    run.finish_timing(timing)
    return guide_result(run, final["result"], timing)


async def guide_profile(run):
    if run.level < 2:
        return {}
    if run.level == 2:
        result = await run.call(
            "query_user_data",
            filters={
                "knowledge_level": "profile",
                "model_key": "preferences",
                "status": "active",
            },
            fields=["field", "text", "refs"],
            limit=1,
        )
    else:
        result = await run.call("get_profile")
    return {
        row["field"]: row["text"].strip()
        for row in result["items"]
        if row.get("text") and row["text"].strip()
    }


async def generate_guide(run, path, timeout, context):
    articles = articles_from(json.loads(path.read_text()))
    result = {}
    run.write.event("执行", f"导读输入 · {len(articles)} 篇文章 · {timeout:g} 秒")
    for i, article in enumerate(articles, 1):
        run.write.event(
            "中间结果",
            f"文章 {i} · {article['title']}\n    {article['summary']}",
        )

    def log_guide(message, *, result=False):
        run.write.event("中间结果" if result else "执行", message)

    run.write.profiles(context["user_profile_context"])
    first_ms = None
    run.write("\n【个性化阅读推荐】\n")

    def display(number, card):
        nonlocal first_ms
        if not run.remote:
            run.check()
        if first_ms is None:
            run.first_output = time.monotonic()
            first_ms = round((run.first_output - run.start) * 1000)
        run.write(f"\n{number}. {card['recommendation']}\n")
        run.write(f"   推荐理由　{card['reason']}\n")
        action = "探索相关内容" if card["type"] == "profile_discovery" else "问问 AI"
        run.write(f"   {action}（下发预览）\n{card['dispatch_prompt']}\n", "出处")

    await run.verify()
    run.write.event("执行", "单次请求生成五条推荐，逐条显示")
    run.guide_model_calls += 1
    cards, stop = await recommend(
        articles, context, display, timeout=timeout, trace=log_guide
    )
    count = len(cards)
    await run.verify()
    result.update(
        context=context,
        agent_tools=run.agent_tools,
        context_tools=[
            item["tool"] for item in run.trace if item["phase"] == "context_agent"
        ],
        context_rounds=run.calls,
        recommendations=cards,
        questions=[card["question"] for card in cards],
        reasons=[card["reason"] for card in cards],
        sources=[
            {"title": card["articles"][0]["title"], "url": card["articles"][0]["url"]}
            if len(card["articles"]) == 1
            else {"articles": card["articles"]}
            for card in cards
        ],
        model_count=count,
        stop_reason=stop,
        first_question_ms=first_ms,
    )
    if stop:
        run.write(f"\n本次通过校验 {count} 条推荐 · {stop}\n")
    result["agent_trace"] = run.trace
    return result


def guide_result(run, result, timing):
    timing["planning_rounds"] = []
    timing["retrieval_rounds"] = [item["ms"] for item in run.trace]
    timing["assembly"] = max(0, timing["retrieval"] - sum(timing["retrieval_rounds"]))
    stats = {
        "context_model_calls": 0,
        "answer_model_calls": 0,
        "guide_model_calls": run.guide_model_calls,
        "retrieval_rounds": run.calls,
        "tool_calls": run.calls,
        "supplement_calls": 0,
        "duplicates_skipped": 0,
    }
    run.write.event(
        "调用统计",
        f"画像读取 {run.calls} 次 · 导读模型 {run.guide_model_calls} 次 · 有效推荐 {result['model_count']}/5 条",
    )
    return {**result, "timing_ms": timing, "call_stats": stats}
