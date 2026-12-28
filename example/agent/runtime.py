"""Two real model workflows, with local or remote site tools."""

import json
import os
import re
import sys
import time
from typing import TypedDict
from uuid import uuid4

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_model_call, wrap_tool_call
from langchain_core.messages import AIMessageChunk
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from personainsight.core.config import ACCOUNTS, DEMO_DATASETS, ROOT
from personainsight.providers.llm import endpoint

from example.console import Console, params
from example.remote import RemoteContext, agent_evidence, mcp_call

from .context import ContextAgent, Selection
from .guide import generate_guide, guide_profile
from .prompts import SYSTEM
from .web import tavily_search


def model():
    llm = endpoint()
    return ChatOpenAI(
        model=llm.model,
        api_key=llm.key,
        base_url=llm.base_url,
        streaming=True,
        temperature=0,
        timeout=llm.timeout,
        max_retries=1,
        extra_body={"enable_thinking": False},
    )


class AgentState(TypedDict, total=False):
    question: str
    selection: Selection
    context: dict
    answer: str
    result: dict


class Run:
    """One request, one scoped tool session, one source ledger."""

    def __init__(self, session, site, question, level, scope, write, *, limits=None):
        self.limits = limits
        self.session, self.site, self.q = session, site, question
        self.remote = isinstance(site, RemoteContext)
        self.version = site.version if self.remote else site.version()
        self.enabled = (
            site.enabled if self.remote else site.get("personalization", True)
        )
        self.level = level if self.enabled else 0
        self.write = write if isinstance(write, Console) else Console(write)
        self.calls = 0
        self.answer_model_calls = 0
        self.guide_model_calls = 0
        self.trace, self.refs, self.sources = [], set(), {}
        self.fields, self.quotes, self.extra = {}, {}, {}
        self.agent_tools = []
        self.web_rows = None
        self.phase = "context_agent"
        self.scope = scope
        self.online = False
        self.web_terms = []
        self.start = time.monotonic()
        self.first_output = None
        self.revision = None if self.remote else self.db_revision()

    def db_revision(self):
        return self.site.revision()

    async def verify(self):
        if self.remote:
            await self.site.verify()
        else:
            self.check()

    def check(self, streaming=False):
        revision = self.db_revision()
        if streaming and revision == self.revision:
            return
        if self.site.version() != self.version or self.enabled != self.site.get(
            "personalization", True
        ):
            raise RuntimeError("数据或授权变化，请重试")
        self.revision = revision

    async def call(self, name, **args):
        await self.verify()
        if name == "tavily_search":
            if not self.online or self.phase != "answer_agent":
                raise PermissionError("本轮不允许联网")
        elif (
            self.phase == "guide" and name == "query_user_data" and not self.agent_tools
        ):
            self.agent_tools.append(name)
        elif self.phase != "context_agent":
            raise RuntimeError("站内数据只能在上下文准备阶段读取")
        start = time.monotonic()
        self.calls += 1
        number = self.calls
        self.write.event(
            "调用工具" if name == "tavily_search" else "自动召回",
            f"#{number} {name} · {params(args)}",
        )
        if name == "tavily_search":
            result = await tavily_search(**args)
        elif name == "get_profile":
            profiles = (
                await self.site.call(name, args)
                if self.remote
                else await mcp_call(self.session, name, args)
            )
            rows = [
                {"kind": "profile", "field": key, **value}
                for key, value in profiles.items()
            ]
            result = agent_evidence({"items": rows}, self.site.uid)
        elif self.remote:
            result = await self.site.retrieve(name, args)
        else:
            result = agent_evidence(
                await mcp_call(self.session, name, args), self.site.uid
            )
        await self.verify()
        ms = round((time.monotonic() - start) * 1000)
        self.trace.append({"tool": name, "args": args, "ms": ms, "phase": self.phase})
        self.write.result(name, result, ms, number)
        return result

    def article(self, row):
        aid = row["article_id"]
        self.sources[aid] = {
            "title": row["title"],
            "url": self.site.articles[aid].get("url"),
        }

    async def search_web(self):
        if self.web_rows is not None:
            return self.web_rows
        query = " ".join(self.web_terms)
        rows = (
            await self.call(
                "tavily_search",
                query=query,
                max_results=8,
            )
        )["items"]
        result = []
        for row in rows:
            key = next(
                (k for k, v in self.sources.items() if v["url"] == row["url"]), None
            )
            if not key:
                key = f"W{1 + sum(k.startswith('W') for k in self.sources)}"
            self.sources[key] = {"title": row["title"], "url": row["url"]}
            result.append(
                {"id": key, "title": row["title"], "excerpt": row["content"][:1400]}
            )
        self.web_rows = result
        return result

    async def stream(self, context, prompt):
        @tool("tavily_search")
        async def web() -> list:
            """仅检索与本轮问题相关的公开文章。程序限定检索词，不接收个人资料。"""
            return await self.search_web()

        tools = [web] if self.online else []
        self.agent_tools = [t.name for t in tools]
        self.write.event(
            "执行", "create_agent 可用工具 · " + ("tavily_search" if tools else "无")
        )
        turn = 0

        @wrap_model_call
        async def log_model(request, handler):
            nonlocal turn
            turn += 1
            self.answer_model_calls += 1
            await self.verify()
            self.write.event("执行", f"Answer Agent · 第 {turn} 轮模型调用")
            return await handler(request)

        @wrap_tool_call
        async def log_tool(request, handler):
            call = request.tool_call
            self.write.event("调用工具", f"{call['name']} · {params(call['args'])}")
            try:
                reply = await handler(request)
            except Exception as exc:
                self.write.event("失败", f"{call['name']} · {type(exc).__name__}")
                raise
            await self.verify()
            if getattr(reply, "status", None) == "error":
                self.write.event("失败", str(reply.content))
            else:
                self.write.context("tavily_search", reply.content)
            return reply

        graph = create_agent(
            model(), tools=tools, system_prompt=prompt, middleware=[log_model, log_tool]
        )
        chunks = []
        pending = ""
        next_check = 0.0

        def emit(text):
            # Only the source ledger may print URLs. Suppress model-generated
            # links even when a scheme or citation spans multiple stream chunks.
            text = re.sub(r"(?i)(?:https?://|www\.)[^\s）)。，]+", "", text)
            text = re.sub(
                r"\[([A-Z]\d[\w-]*)\]",
                lambda m: m[0] if m[1] in self.sources else "",
                text,
            )
            if not text or re.search("模拟链接|示例链接|占位链接|此处为模拟", text):
                return
            if not chunks:
                self.first_output = time.monotonic()
                self.write("\n【最终回答】\n")
            chunks.append(text)
            self.write(text)

        async for msg, meta in graph.astream(
            {"messages": [("user", json.dumps(context, ensure_ascii=False))]},
            config={"recursion_limit": 16},
            stream_mode="messages",
        ):
            if (
                meta.get("langgraph_node") != "model"
                or not isinstance(msg, AIMessageChunk)
                or not msg.text
            ):
                continue
            if self.online and self.web_rows is None:
                continue
            if not self.remote:
                self.check(streaming=True)
            elif self.write.write and time.monotonic() >= next_check:
                # Verify before the first delta, then bound checks during long answers.
                await self.verify()
                next_check = time.monotonic() + 2
            pending += msg.text
            while "\n" in pending:
                line, pending = pending.split("\n", 1)
                emit(line + "\n")
            # Immediately release normal text. Hold ambiguous prefixes and
            # unfinished citations until the rest of the token arrives.
            if not self.online and not re.search(
                r"(?i)https?:|www\.|(?:h|ht|htt|https?|w|ww|www)$|\[[^\]]*$", pending
            ):
                emit(pending)
                pending = ""
        await self.verify()
        emit(pending)
        return "".join(chunks)

    async def finalize(self, state):
        await self.verify()
        text = state["answer"]
        if not text.strip():
            raise RuntimeError("没有收到基于工具结果的回答")
        cited = list(dict.fromkeys(re.findall(r"\[([A-Za-z][A-Za-z0-9_-]*)\]", text)))
        sources = {k: self.sources[k] for k in cited if k in self.sources}
        if "records" in self.extra or (not sources and not self.online):
            sources.update(self.sources)
        if sources:
            self.write("\n\n【出处】文章出处\n", "出处")
            for key, row in sources.items():
                self.write(
                    f"[{key}] 《{row['title']}》  {row['url'] or '2012 站内文章'}\n",
                    "出处",
                )
        elif self.refs and self.remote:
            self.write(f"\n【出处】已核验 {len(self.refs)} 条远程证据\n", "出处")
        elif self.refs:
            from personainsight.engine.lifecycle.policy import category

            docs = self.site.visible()
            kinds = sorted(
                {category(docs[r]) or "基本资料" for r in self.refs if r in docs}
            )
            self.write("\n\n【出处】资料来源　" + "、".join(kinds) + "\n", "出处")
        links = [s["url"] for s in sources.values() if s["url"]]
        if self.online and not links:
            self.write("\n未获得带有效引用的公开文章。\n")
        self.write("\n")
        return {
            "result": dict(
                route=state["selection"].task,
                selection=state["selection"].model_dump(),
                context_tools=self.context_tools,
                context_rounds=self.context_rounds,
                intent=self.intent,
                context=state["context"],
                web_context=self.web_rows or [],
                agent_tools=self.agent_tools,
                answer=text,
                trace_id=uuid4().hex,
                level=self.level,
                agent_trace=self.trace,
                evidence_refs=sorted(self.refs),
                profile=self.fields,
                quotes=self.quotes,
                sources=sources,
                links=links,
                complete=state["selection"].complete
                and (not self.online or bool(links)),
                **self.extra,
            )
        }

    async def workflow(self, guide_input):
        controller = None if guide_input else ContextAgent(self)
        timing = {}

        async def prepare(state):
            await self.verify()
            self.write.event("问题", self.q)
            self.write.event(
                "执行",
                f"LangGraph · L{self.level} · {self.scope}",
            )
            return {"question": self.q}

        async def context_agent(state):
            self.retrieval_start = time.monotonic()
            selection = await controller.select(model(), [])
            self.context_rounds = controller.rounds
            return {"selection": selection}

        async def assemble_context(state):
            selection = state["selection"]
            self.phase = "assemble"
            await self.verify()
            context = controller.assemble(selection)
            self.web_terms = selection.web_terms
            self.online = self.scope != "site" and bool(self.web_terms)
            self.write.event(
                "送入模型", json.dumps(context, ensure_ascii=False, indent=2)
            )
            timing["retrieval"] = round(
                (time.monotonic() - self.retrieval_start) * 1000
            )
            return {"context": context}

        async def answer_agent(state):
            self.phase = "answer_agent"
            answer_start = time.monotonic()
            prompt = SYSTEM + f" 当前北京时间 {self.site.now.isoformat()}。"
            if self.online:
                prompt += " 必须先调用 tavily_search，按返回的 [W编号] 引用文章。"
            answer = await self.stream(state["context"], prompt)
            if not answer.strip():
                await self.verify()
                self.write.event("执行", "未收到回答正文，使用当前上下文重试一次")
                answer = await self.stream(state["context"], prompt)
            timing["generation"] = round((time.monotonic() - answer_start) * 1000)
            return {"answer": answer}

        async def read_profile(state):
            started = time.monotonic()
            fields = await guide_profile(self)
            timing["retrieval"] = round((time.monotonic() - started) * 1000)
            return {"context": {"question": self.q, "user_profile_context": fields}}

        async def guide_node(state):
            self.phase = "guide"
            guide_start = time.monotonic()
            data = await generate_guide(self, *guide_input, state["context"])
            timing["generation"] = round((time.monotonic() - guide_start) * 1000)
            return {
                "result": dict(
                    data,
                    agent_tools=self.agent_tools,
                    context_tools=[
                        item["tool"]
                        for item in self.trace
                        if item["phase"] == "context_agent"
                    ],
                    context_rounds=self.calls - len(self.agent_tools),
                    context=state["context"],
                )
            }

        graph = StateGraph(AgentState)
        nodes = (
            [prepare, read_profile, guide_node]
            if guide_input
            else [prepare, context_agent, assemble_context, answer_agent, self.finalize]
        )
        previous = START
        for node in nodes:
            graph.add_node(node.__name__, node)
            graph.add_edge(previous, node.__name__)
            previous = node.__name__
        graph.add_edge(previous, END)
        final = await graph.compile().ainvoke({"question": self.q})
        start = (
            self.write.started_at if self.write.started_at is not None else self.start
        )
        if self.first_output is not None:
            timing["first_output"] = round((self.first_output - start) * 1000)
        timing["total"] = round((time.monotonic() - start) * 1000)
        timing["startup"] = round((self.start - start) * 1000)
        if guide_input:
            supplement_ms = sum(
                item["ms"] for item in self.trace if item["phase"] == "guide"
            )
            timing["retrieval"] += supplement_ms
            timing["generation"] -= supplement_ms
            timing["planning_rounds"] = []
            timing["retrieval_rounds"] = [item["ms"] for item in self.trace]
            timing["assembly"] = max(
                0, timing["retrieval"] - sum(timing["retrieval_rounds"])
            )
            stats = {
                "context_model_calls": 0,
                "answer_model_calls": 0,
                "guide_model_calls": self.guide_model_calls,
                "retrieval_rounds": self.calls,
                "tool_calls": self.calls,
                "supplement_calls": len(self.agent_tools),
                "duplicates_skipped": 0,
            }
            self.write.event(
                "调用统计",
                f"画像读取 {self.calls - len(self.agent_tools)} 次 · 补查 {len(self.agent_tools)}/1 次 · 导读模型 {self.guide_model_calls} 次",
            )
            return {**final["result"], "timing_ms": timing, "call_stats": stats}
        timing["assembly"] = max(
            0, timing["retrieval"] - sum(controller.plan_ms) - sum(controller.batch_ms)
        )
        timing["planning_rounds"] = controller.plan_ms
        timing["retrieval_rounds"] = controller.batch_ms
        stats = {
            "context_model_calls": len(controller.plan_ms),
            "answer_model_calls": self.answer_model_calls,
            "retrieval_rounds": controller.rounds,
            "tool_calls": controller.count,
            "duplicates_skipped": controller.skipped,
        }
        self.write.event(
            "调用统计",
            f"检索 {controller.rounds}/{controller.limits.max_rounds} 轮 · 规划模型 {len(controller.plan_ms)} 次 · 站内工具 {controller.count} 次 · 跳过重复查询 {controller.skipped} 次 · 回答模型 {self.answer_model_calls} 次",
        )
        return {**final["result"], "timing_ms": timing, "call_stats": stats}


async def execute(
    site, user, question, level, scope, write, guide_input=None, *, limits=None
):
    if ACCOUNTS.get(user) != site.uid:
        raise PermissionError("MCP 用户与当前会话不一致")
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "personainsight.mcp"],
        cwd=ROOT,
        env={**os.environ, "SITE_USER": user, "SITE_DATASET": site.dataset},
    )
    async with (
        stdio_client(params) as (recv, send),
        ClientSession(recv, send) as session,
    ):
        await session.initialize()
        run = Run(session, site, question, level, scope, write, limits=limits)
        return await run.workflow(guide_input)


async def ask(site, user, question, level=3, scope="auto", *, write=None, limits=None):
    return await execute(site, user, question, level, scope, write, limits=limits)


async def guide(site, path, timeout, *, write=None, level=3, limits=None):
    user = next(k for k, v in ACCOUNTS.items() if v == site.uid)
    question = json.loads((DEMO_DATASETS / "fixtures/menu.json").read_text())[-1]
    return await execute(
        site, user, question, level, "site", write, (path, timeout), limits=limits
    )
