import json
import time

from personainsight.models.registry import OBSERVATIONS, PROFILES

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
    return {row["field"]: row["text"] for row in result["items"] if row.get("text")}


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

    reasons, sources, times = [], [], []
    self.write("\n【导读问题】\n")

    def question(q):
        if not self.remote:
            self.check()
        if not times:
            self.first_output = time.monotonic()
        times.append(round((time.monotonic() - self.start) * 1000))
        self.write(f"\n{len(times)}. {q}\n")

    def reason(value):
        reasons.append(value)
        source = sources[-1]
        self.write(f"   {value}\n")
        self.write(f"   出处　《{source['title']}》 {source['url'] or ''}\n", "出处")

    qs = []
    remaining = articles
    deadline = time.monotonic() + timeout
    fields = context["user_profile_context"]
    directions = {
        key: [
            OBSERVATIONS[code].name
            for code in model.observations
            if OBSERVATIONS[code].enabled
        ]
        for key, model in PROFILES.items()
        if self.level == 3 and model.enabled and key not in fields
    }
    missing = [key for key, names in directions.items() if names]
    self.write.profiles(fields)
    attempts = 0
    while attempts < 3:
        if attempts:
            self.write.event(
                "执行", f"重新生成尚未通过校验的 {len(remaining)} 篇文章的导读…"
            )
        await self.verify()
        self.guide_model_calls += 1
        batch, _, stop = await recommend(
            remaining,
            context,
            question,
            missing=missing,
            timeout=max(0, deadline - time.monotonic()),
            sources=sources,
            trace=log_guide,
            emit_reason=reason,
            distinct=len(articles) >= 5,
            target=5 - len(qs),
        )
        requested = stop.removeprefix("补查|")
        if stop.startswith("补查|") and requested in missing:
            self.write.event("执行", f"导读补查 1/1 · {requested}")
            evidence = await self.call(
                "query_user_data",
                filters={
                    "knowledge_level": "observation",
                    "status": "active",
                    "IN": {"observation_direction": directions[requested]},
                },
                fields=["field", "text", "refs"],
                limit=3,
            )
            context["supplement"] = {
                requested: [row["text"] for row in evidence["items"] if row.get("text")]
            }
            missing = []
            continue
        missing = []
        attempts += 1
        qs.extend(batch)
        remaining = [
            a
            for a in remaining
            if not any(
                a["title"] == r["title"] and a.get("url") == r["url"] for r in sources
            )
        ]
        if (
            len(qs) >= 5
            or not remaining
            or len(articles) < 5
            or time.monotonic() >= deadline
            or stop != "模型有效结果不足五组"
        ):
            break
    count = len(qs)
    await self.verify()
    result.update(
        questions=qs,
        reasons=reasons,
        sources=sources,
        model_count=count,
        stop_reason=stop,
        first_question_ms=times[0] if times else None,
    )
    if stop:
        self.write(f"\n本次通过校验 {count} 题 · {stop}\n")
    result["agent_trace"] = self.trace
    return result
