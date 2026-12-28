"""Context Agent selects opaque handles. Only original data crosses into the answer."""

import asyncio
import json
import re
import time
from datetime import date, timedelta

from langchain_core.tools import tool
from personainsight.engine.lifecycle.policy import DAYS
from personainsight.engine.observations import DIRECTION_GROUP, MODELS
from personainsight.engine.retrieval import Filters
from personainsight.engine.retrieval.temporal import Mode
from personainsight.models.retrieval import (
    Fields,
    Group,
    Periods,
    QueryFilters,
    Sort,
    Weights,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .planning import FOLLOWUP, PLAN, QUERY_RULES, Followup, Intent, RetrievalLimits
from .web import PUBLIC


class ToolInputError(ValueError):
    """A rejected tool argument the model can correct."""


def normalize_tool_args(args):
    """Some model providers serialize individual JSON containers twice."""
    args = args.copy()
    for key in ("filters", "fields", "cursor", "periods", "behavior_weights"):
        value = args.get(key)
        if isinstance(value, str):
            try:
                decoded = json.loads(value)
            except json.JSONDecodeError:
                continue
            if isinstance(decoded, (list, dict)):
                args[key] = decoded
    return args


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    task: str = Field(min_length=1, max_length=50)
    selected: list[str] = Field(max_length=80)
    web_terms: list[str] = Field(max_length=30)
    complete: bool
    missing: list[str] = Field(max_length=8)


class ContextAgent:
    def __init__(self, run):
        self.run = run
        self.limits = getattr(run, "limits", None) or RetrievalLimits()
        self.results = []
        self.requested_profiles = []
        self.recent = False
        self.recent_window = None
        self.seen = set()
        self.skipped = 0
        self.plan_ms = []
        self.batch_ms = []
        self.ledger = {}
        self.completed = {}
        self.inflight = set()
        self.profile_checked = False
        self.count = 0
        self.rounds = 0
        self.tools = self.build_tools()

    def add(self, kind, row, display):
        key = f"K{len(self.ledger) + 1}"
        self.ledger[key] = (kind, row)
        self.run.write.event(
            "中间结果",
            f"{key} · {kind} · "
            + str(
                display.get("model_key")
                or display.get("field")
                or display.get("title")
                or display.get("category")
                or display.get("id")
                or "精确查询"
            ),
        )
        return {"key": key, **display}

    async def fetch(self, name, **args):
        if self.count >= self.limits.max_tool_calls:
            raise ValueError("已达站内查询上限")
        self.count += 1
        return await self.run.call(name, **args)

    def build_tools(self):
        async def read(name, filters, **args):
            if self.profile_only and filters.knowledge_level != "profile":
                raise ValueError("本轮仅允许读取 profile")
            if self.preference_only and filters.model_key != "preferences":
                raise ValueError("本轮只允许读取 model_key=preferences")
            if args.get("limit") == 0 and filters.knowledge_level != "fact":
                raise ValueError("limit=0 仅用于 fact 统计，读取画像正文请使用 1 到 20")
            if (
                self.profile_checked
                and filters.knowledge_level == "profile"
                and not getattr(filters, "memory_id", None)
            ):
                raise ValueError("所需画像已查询，请复用首轮结果，缺项请核实其他层级")
            terms = filters.model_dump(mode="json", exclude_none=True)
            if self.profile_only and args.get("expand_sources"):
                raise ValueError("仅允许读取画像摘要")
            # Models sometimes repeat a single day as an equivalent half-open range.
            day = filters.event_date
            if day and (args.get("start") or args.get("end")):
                if (
                    args.get("start") != day.isoformat()
                    or day == date.max
                    or args.get("end") != (day + timedelta(days=1)).isoformat()
                ):
                    raise ValueError(
                        "单日 event_date 与 start、end 冲突，请只传一种日期条件"
                    )
                args["start"] = args["end"] = None
            requested = args.get("fields")
            if requested:
                # Keep evidence handles private even on projected responses.
                args["fields"] = sorted(
                    {*requested, "kind", "field", "refs", "memory_id"}
                )
            # Cache only within this question, after validation and normalization.
            signature = json.dumps(
                [name, terms, args, sorted(requested or [])], sort_keys=True
            )
            if self.limits.enable_dedup and signature in self.completed:
                await self.run.verify()
                return self.completed[signature]
            if self.limits.enable_dedup and signature in self.inflight:
                raise ValueError("相同查询正在执行")
            self.inflight.add(signature)
            try:
                data = await self.fetch(name, filters=terms, **args)
            finally:
                self.inflight.discard(signature)

            def display(row):
                return {
                    k: v
                    for k, v in row.items()
                    if k not in ("refs", "memory_id")
                    and v is not None
                    and (not requested or k in requested)
                }

            if name == "query_user_data" and filters.knowledge_level == "fact":
                page = {k: v for k, v in data.items() if k != "version"}
                page.update(
                    filters=terms,
                    start=args.get("start"),
                    end=args.get("end"),
                    statistics_only=args.get("limit") == 0,
                    group_by=args.get("group_by"),
                    periods=data.get("periods"),
                )
                result = [
                    self.add(
                        "page",
                        page,
                        {**page, "items": [display(r) for r in data["items"]]},
                    )
                ]
            else:
                result = {
                    "items": [self.add("memory", r, display(r)) for r in data["items"]],
                    **{k: data[k] for k in ("cursor", "count") if k in data},
                }
            self.completed[signature] = result
            return result

        @tool
        async def search_memories(
            query: str,
            filters: Filters,
            top_k: int = 5,
            start: date | None = None,
            end: date | None = None,
            temporal_mode: Mode = "semantic",
            half_life_days: int | None = None,
            time_weight: float | None = None,
            min_score: float = 0,
            behavior_weights: Weights | None = None,
            sort_by: Sort = "relevance",
            fields: Fields | None = None,
            expand_sources: bool = False,
        ) -> dict:
            """min_score 为最低原始相关度 0～1，behavior_weights 例如 {"favorite":2}，sort_by=popularity 按本人文章互动次数排序。fields 选择字段，expand_sources 展开来源。Mem0 语义检索，top_k 1 到 20。北京时间 YYYY-MM-DD，含 start 不含 end。semantic 不衰减，balanced 默认权重 0.3 半衰期 14 天，recent 默认 0.7 和 7 天。后两种可选 time_weight 0 到 1 和 half_life_days 1 到 3650。"""
            return await read(
                "search_memories",
                filters,
                query=query,
                top_k=top_k,
                start=start.isoformat() if start else None,
                end=end.isoformat() if end else None,
                temporal_mode=temporal_mode,
                half_life_days=half_life_days,
                time_weight=time_weight,
                min_score=min_score,
                behavior_weights=behavior_weights,
                sort_by=sort_by,
                fields=fields,
                expand_sources=expand_sources,
            )

        @tool
        async def query_user_data(
            filters: QueryFilters,
            start: date | None = None,
            end: date | None = None,
            limit: int = 10,
            cursor: list[int | str] | None = None,
            group_by: Group | None = None,
            periods: Periods | None = None,
            fields: Fields | None = None,
            expand_sources: bool = False,
        ) -> dict | list:
            """精确查询。已知记录 ID 时使用 filters.memory_id 单条查询，不与日期、分页、组合过滤或统计混用。group_by=day/week/topic 分组，periods 传多个 {start,end} 对比，与顶层起止日期互斥。fields 选择字段，expand_sources 展开来源。fact 返回事件总数 count、去重文章数 articles 和最新明细。北京时间 YYYY-MM-DD，含 start 不含 end。limit 0 到 20，下一页原样传 cursor。"""
            return await read(
                "query_user_data",
                filters,
                start=start.isoformat() if start else None,
                end=end.isoformat() if end else None,
                limit=min(limit, 20),
                cursor=cursor,
                group_by=group_by,
                periods=[p.model_dump(mode="json") for p in periods]
                if periods
                else periods,
                fields=fields,
                expand_sources=expand_sources,
            )

        return [search_memories, query_user_data]

    async def plan(self, llm, schema, prompt, payload):
        started = time.monotonic()
        response = await llm.bind(response_format={"type": "json_object"}).ainvoke(
            [
                ("system", prompt + QUERY_RULES),
                ("user", json.dumps(payload, ensure_ascii=False)),
            ]
        )
        elapsed = round((time.monotonic() - started) * 1000)
        self.plan_ms.append(elapsed)
        self.run.write.event(
            "耗时", f"第 {len(self.plan_ms)} 次检索规划 · {elapsed / 1000:.2f} 秒"
        )
        await self.run.verify()
        raw = (
            response.text.strip()
            .removeprefix("```json")
            .removeprefix("```")
            .removesuffix("```")
        )
        return schema.model_validate_json(raw)

    def initial_queries(self, intent, keys):
        run = self.run
        if self.preference_only:
            keys = ["preferences"]
        if self.profile_only:
            keys = keys or list(MODELS)
        days = intent.recent_interest_days
        if not days and re.search(
            r"(最近|近期|近来)(?:最|主要|都|在|的|比较|重点|我)*(?:关注|兴趣|感兴趣)",
            run.q,
        ):
            days = 7
        if days and not self.profile_only:
            end = run.site.now.date() + timedelta(days=1)
            self.recent = True
            self.recent_window = {
                "from_inclusive": str(end - timedelta(days=days)),
                "through_inclusive": str(end - timedelta(days=1)),
                "days": days,
            }
            return [
                {
                    "tool": "query_user_data",
                    "filters": {"knowledge_level": "fact"},
                    "start": str(end - timedelta(days=days)),
                    "end": str(end),
                    "group_by": "topic",
                    "limit": self.limits.fact_top_k,
                    "fields": [
                        "occurred_at",
                        "source_type",
                        "topic",
                        "title_at_event",
                        "article_id",
                    ],
                },
                {
                    "tool": "search_memories",
                    "query": run.q,
                    "filters": {"knowledge_level": "observation"},
                    "start": str(end - timedelta(days=days)),
                    "end": str(end),
                    "temporal_mode": "recent",
                },
            ]
        if keys and (
            self.profile_only
            or (intent.explicit_personal_request and not intent.queries)
        ):
            self.requested_profiles = keys
            filters = {"knowledge_level": "profile", "IN": {"model_key": keys}}
            if self.preference_only:
                filters = {"knowledge_level": "profile", "model_key": "preferences"}
            queries = [
                {
                    "tool": "query_user_data",
                    "filters": filters,
                    "fields": ["model_key", "text"],
                    "limit": min(len(keys), self.limits.profile_limit),
                }
            ]
            if not self.profile_only and len(keys) > 1:
                terms = " ".join(MODELS[k][0] for k in keys)
                if "current_focus" in keys:
                    terms += " 负责项目 职责 技术评审 Owner"
                queries.extend(
                    {
                        "tool": "search_memories",
                        "query": terms,
                        "filters": {"knowledge_level": level},
                        "temporal_mode": "balanced",
                    }
                    for level in ("fact", "memory", "observation")
                )
            return queries
        return intent.queries

    async def batch(self, queries, cap):
        tools = {tool.name: tool for tool in self.tools}
        jobs = []
        errors = []
        for original in queries:
            args = normalize_tool_args(original)
            name = args.pop("tool", None)
            if (
                not isinstance(name, str)
                or name not in tools
                or not isinstance(args.get("filters"), dict)
            ):
                errors.append("请提供合法的 tool 和 filters")
                continue
            level = args["filters"].get("knowledge_level")
            if not isinstance(level, (str, type(None))):
                errors.append("knowledge_level 应为字符串")
                continue
            if self.profile_checked and level == "profile":
                self.skipped += 1
                continue
            if name == "search_memories":
                args.setdefault("top_k", self.limits.size(level))
            if set(args) - tools[name].args.keys():
                errors.append(f"{name} 参数不在工具定义中")
                continue
            # A larger page alone cannot justify another round; cursors can.
            signature = json.dumps(
                [
                    name,
                    {k: v for k, v in args.items() if k not in ("top_k", "limit")},
                    args.get("limit") == 0,
                ],
                sort_keys=True,
            )
            if self.limits.enable_dedup and signature in self.seen:
                self.skipped += 1
                continue
            if len(jobs) >= cap:
                errors.append("查询数量超过本轮预算")
                break
            self.seen.add(signature)
            jobs.append((name, args, signature))
        if not jobs:
            return errors
        self.rounds += 1
        self.run.write.event(
            "执行",
            f"Context Agent · 第 {self.rounds}/{self.limits.max_rounds} 轮检索 · 并行 {len(jobs)} 项",
        )

        async def execute(name, args, signature):
            try:
                result = await tools[name].ainvoke(args)
            except ValueError as exc:
                self.seen.discard(signature)
                if isinstance(exc, ValidationError):
                    detail = exc.errors(include_input=False)[0]
                    field = ".".join(map(str, detail["loc"]))
                    return f"{name} · {field} · {detail['msg'][:150]}"
                return f"{name} · {str(exc)[:200]}"
            self.results.append((name, args, result))
            return None

        started = time.monotonic()
        failures = await asyncio.gather(*(execute(*job) for job in jobs))
        elapsed = round((time.monotonic() - started) * 1000)
        self.batch_ms.append(elapsed)
        self.run.write.event(
            "耗时", f"第 {self.rounds} 轮并行检索 · {elapsed / 1000:.2f} 秒"
        )
        return errors + [failure for failure in failures if failure]

    def gaps(self):
        missing = []
        matched = set()
        for kind, row in self.ledger.values():
            if kind == "memory" and row.get("kind") == "profile" and row.get("text"):
                matched.add(row.get("model_key", row.get("field")))
        for key in self.requested_profiles:
            if key not in matched:
                missing.append(MODELS[key][0])
        for name, args, data in self.results:
            if (
                name == "search_memories"
                and not data["items"]
                and not (self.requested_profiles or self.recent)
            ):
                missing.append(args["query"][:80])
            if isinstance(data, list) and self.recent and not data[0]["items"]:
                missing.append("所查时段内没有行为记录")
            if (
                name == "query_user_data"
                and isinstance(data, dict)
                and not data["items"]
                and not self.requested_profiles
            ):
                missing.append(
                    args["filters"].get("knowledge_level") or "精确查询未命中"
                )
        return list(dict.fromkeys(missing))

    async def select(self, llm, articles):
        run = self.run
        limits = self.limits
        today = run.site.now.date()
        monday = today - timedelta(days=today.weekday())
        cap = min(limits.max_tool_calls, limits.max_parallel_calls)
        payload = {
            "question": run.q,
            "scope": run.scope,
            "level": run.level,
            "articles": articles,
            "profiles": MODELS,
            "directions": list(DIRECTION_GROUP),
            "categories": list(DAYS),
            "public_terms": list(PUBLIC),
            "time": run.site.now.isoformat(),
            "calendar": {
                "本周一": str(monday),
                "上周一": str(monday - timedelta(days=7)),
                "明天": str(today + timedelta(days=1)),
            },
            "max_calls": cap,
        }
        run.write.event("执行", "Context Agent · 识别任务并规划首轮检索")
        intent = await self.plan(llm, Intent, PLAN, payload)
        run.intent = intent.model_dump(exclude={"queries", "web_terms"})
        run.write.event(
            "中间结果", "任务识别 · " + json.dumps(run.intent, ensure_ascii=False)
        )
        explicit = intent.needs_site_data and intent.explicit_personal_request
        self.preference_only = run.level == 2 and not explicit
        self.profile_only = bool(articles) or self.preference_only
        enabled = intent.needs_site_data and (
            run.level >= 2 or (explicit and not articles)
        )
        run.context_tools = [t.name for t in self.tools] if enabled else []
        keys = list(dict.fromkeys(k for k in intent.profile_keys if k in MODELS))
        queries = self.initial_queries(intent, keys) if enabled else []
        errors = await self.batch(queries, cap) if queries else []
        self.profile_checked = bool(self.requested_profiles) and any(
            args["filters"].get("knowledge_level") == "profile"
            for _, args, _ in self.results
        )
        if enabled and not queries:
            errors.append("缺少站内查询计划")
        web = intent.needs_web and run.scope != "site" and not articles
        approved = {s.casefold(): s for s in PUBLIC}

        def terms(words):
            return (
                list(
                    dict.fromkeys(
                        approved[w.strip().casefold()]
                        for w in words
                        if w.strip().casefold() in approved
                    )
                )[:4]
                if web
                else []
            )

        web_terms = terms(intent.web_terms)
        gaps = self.gaps()
        selected = list(self.ledger)
        pages = []
        if intent.all_pages:
            for name, args, data in self.results:
                page = data[0] if isinstance(data, list) else data
                if page.get("cursor"):
                    pages.append({"tool": name, **args, "cursor": page["cursor"]})
        remaining = min(
            limits.max_followup_calls,
            limits.max_parallel_calls,
            limits.max_tool_calls - self.count,
        )
        missing = []
        if (
            limits.max_rounds > 1
            and remaining
            and (gaps or errors or pages or (web and not web_terms))
        ):
            follow = Followup()
            if (gaps or errors or (web and not web_terms)) and len(pages) < remaining:
                run.write.event(
                    "执行",
                    "核实首轮缺口 · " + "、".join(gaps + errors or ["公开检索词"]),
                )
                evidence = [
                    {"args": args, "result": data} for _, args, data in self.results
                ]
                try:
                    follow = await self.plan(
                        llm,
                        Followup,
                        FOLLOWUP,
                        {
                            **payload,
                            "max_calls": remaining - len(pages),
                            "intent": run.intent,
                            "gaps": gaps,
                            "errors": errors,
                            "evidence": evidence,
                        },
                    )
                except ValidationError:
                    run.write.event("失败", "补查计划格式无效，保留已核实的首轮证据")
                    missing.extend(gaps or ["补查计划无效"])
                if follow.selected is not None:
                    # Never silently discard the first pass on an invalid model handle.
                    if set(follow.selected) <= self.ledger.keys():
                        selected = [
                            k
                            for k in selected
                            if k in follow.selected or self.ledger[k][0] == "page"
                        ]
                    else:
                        missing.append("部分证据编号无效，已保留首轮原始结果")
                web_terms = terms(follow.web_terms) or web_terms
                missing.extend(follow.missing)
            previous = set(self.ledger)
            if enabled and (pages or follow.queries):
                prior_count = len(self.results)
                failures = await self.batch([*pages, *follow.queries], remaining)
                if len(self.results) > prior_count:
                    errors = failures
                else:
                    errors.extend(failures)
                selected.extend(k for k in self.ledger if k not in previous)
        if self.rounds == 1:
            run.write.event("执行", "检索结束，未发起第二轮工具调用")
        if errors and not self.results:
            raise RuntimeError("检索计划未能执行 · " + errors[0])
        if web and not web_terms:
            raise ValueError("没有可用的授权公开检索词")
        if self.recent and "所查时段内没有行为记录" in gaps:
            missing.append("所查时段内没有行为记录")
        if enabled and not selected:
            missing.extend(gaps or ["没有匹配的站内证据"])
        elif self.requested_profiles and not any(
            self.ledger[k][1].get("kind") != "profile" for k in selected
        ):
            missing.extend(gaps)
        if len(selected) > 80:
            missing.append("候选材料超过上限，仅保留部分结果")
        if errors:
            missing.append("部分查询未完成")
        if intent.all_pages and any(
            page.get("cursor")
            and not any(a.get("cursor") == page["cursor"] for _, a, _ in self.results)
            for _, _, data in self.results
            for page in ([data[0]] if isinstance(data, list) else [data])
        ):
            missing.append("明细尚未取全")
        sel = Selection(
            task=intent.task[:50],
            selected=selected[:80],
            web_terms=web_terms,
            complete=not missing,
            missing=list(dict.fromkeys(missing))[:8],
        )
        run.write.event("中间结果", "Context Agent 决策 · " + sel.model_dump_json())
        return sel

    def assemble(self, sel):
        run = self.run
        if not run.remote:
            run.check()
        ctx = {"question": run.q}
        if self.recent_window:
            ctx["requested_activity_window"] = self.recent_window
        if sel.missing:
            ctx["missing_context"] = sel.missing
        visible_refs = run.site.refs if run.remote else run.site.visible().keys()
        records = {}
        seen = set()
        size = 0

        def include(hit):
            run.refs.update(hit["refs"])
            run.quotes.update(hit.get("quotes", {}))
            if hit.get("article_id") in run.site.articles:
                aid = hit["article_id"]
                run.article(
                    {
                        "article_id": aid,
                        "title": hit.get("title_at_event")
                        or run.site.articles[aid]["title"],
                    }
                )
            return {
                k: v
                for k, v in hit.items()
                if k not in ("memory_id", "refs", "score", "temporal")
            }

        for key in dict.fromkeys(sel.selected):
            kind, row = self.ledger[key]
            ident = json.dumps(row, ensure_ascii=False, sort_keys=True)
            identity = row.get("memory_id") or ident
            if identity in seen:
                continue
            seen.add(identity)
            size += len(ident.encode())
            if size > 100000:
                raise ValueError("选择材料过长，请缩小查询范围")

            if kind == "page":
                filters = row["filters"]
                group = (
                    filters.get("source_type") or filters.get("source_name") or "fact"
                )
                criteria = {
                    k: row.get(k)
                    for k in ("filters", "start", "end", "group_by", "periods")
                }
                if group in records and any(
                    records[group][k] != v for k, v in criteria.items()
                ):
                    group = next(
                        (
                            name
                            for name, v in records.items()
                            if all(v[k] == val for k, val in criteria.items())
                        ),
                        f"{group}_{len(records) + 1}",
                    )
                entry = records.setdefault(
                    group,
                    {
                        **criteria,
                        **({"groups": row["groups"]} if "groups" in row else {}),
                        "count": row["count"],
                        "articles": row["articles"],
                        "items": [],
                    },
                )
                for hit in row["items"]:
                    item = include(hit)
                    if item not in entry["items"]:
                        entry["items"].append(item)
                if row["statistics_only"] and not entry["items"]:
                    entry["statistics_only"] = True
                else:
                    entry.pop("statistics_only", None)
                    entry["details_complete"] = len(entry["items"]) == entry["count"]
            elif row["kind"] == "profile" and "text" in row and "sources" not in row:
                include(row)
                run.fields[row["field"]] = {"text": row["text"], "refs": row["refs"]}
                ctx.setdefault("user_profile_context", {})[row["field"]] = row["text"]
            else:
                ctx.setdefault("memory_context", []).append(include(row))
        if records:
            for entry in records.values():
                if entry["end"]:
                    entry["through_date"] = (
                        date.fromisoformat(entry["end"]) - timedelta(days=1)
                    ).isoformat()
                entry.pop("end")
            ctx["statistics"] = [
                {
                    "source": name,
                    "from_inclusive": v["start"] or v["filters"].get("event_date"),
                    "through_inclusive": v.get("through_date")
                    or v["filters"].get("event_date"),
                    "events": v["count"],
                    "distinct_articles": v["articles"],
                    **{
                        k: v[k]
                        for k in ("group_by", "groups", "periods")
                        if v.get(k) is not None
                    },
                }
                for name, v in records.items()
            ]
            ctx["document_context"] = records
            run.extra["records"] = records
        if not run.refs <= visible_refs:
            raise RuntimeError("来源已失效")
        if not run.remote:
            run.check()
        return ctx
