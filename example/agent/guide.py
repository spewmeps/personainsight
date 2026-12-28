import json
import time

from example.question_agent.agent import articles_from, recommend


async def generate_guide(self, path, timeout, fields):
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
    for attempt in range(3):
        if attempt:
            self.write.event("执行", f"补查尚未通过校验的 {len(remaining)} 篇文章…")
        batch, _, stop = await recommend(
            remaining,
            fields,
            question,
            timeout=max(0, deadline - time.monotonic()),
            sources=sources,
            trace=log_guide,
            emit_reason=reason,
            distinct=len(articles) >= 5,
            target=5 - len(qs),
        )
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
