import json
import time

from example.question_agent.agent import articles_from, recommend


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


async def generate_guide(self, path, timeout, context):
    articles = articles_from(json.loads(path.read_text()))
    result = {}
    self.write.event("执行", f"导读输入 · {len(articles)} 篇文章 · {timeout:g} 秒")
    for i, article in enumerate(articles, 1):
        self.write.event(
            "中间结果",
            f"文章 {i} · {article['title']}\n    {article['summary']}",
        )

    def log_guide(message, *, result=False):
        self.write.event("中间结果" if result else "执行", message)

    self.write.profiles(context["user_profile_context"])
    first_ms = None
    self.write("\n【个性化阅读推荐】\n")

    def display(number, card):
        nonlocal first_ms
        if not self.remote:
            self.check()
        if first_ms is None:
            self.first_output = time.monotonic()
            first_ms = round((self.first_output - self.start) * 1000)
        self.write(f"\n{number}. {card['recommendation']}\n")
        self.write(f"   推荐理由　{card['reason']}\n")
        action = "探索相关内容" if card["type"] == "profile_discovery" else "问问 AI"
        self.write(f"   {action}（下发预览）\n{card['dispatch_prompt']}\n", "出处")

    await self.verify()
    self.write.event("执行", "单次请求生成五条推荐，逐条显示")
    self.guide_model_calls += 1
    cards, stop = await recommend(
        articles, context, display, timeout=timeout, trace=log_guide
    )
    count = len(cards)
    await self.verify()
    result.update(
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
        self.write(f"\n本次通过校验 {count} 条推荐 · {stop}\n")
    result["agent_trace"] = self.trace
    return result
