"""CLI. Only explicit producer commands and the walkthrough create memories."""

import argparse
import asyncio
import json
import os
import sys
import time
import tomllib
from datetime import date
from pathlib import Path

import httpx
from personainsight.cli.bootstrap_admin import bootstrap_admin
from personainsight.cli.spark_sync import add_w3id_argument
from personainsight.core.config import (
    ACCOUNTS,
    DEMO_DATASETS,
    ROOT,
    configure,
    digest,
    encode,
)
from personainsight.core.resources import DASHBOARD_PORT, flag
from personainsight.engine.knowledge import LEVELS, PROFILE_TYPES
from personainsight.engine.retrieval import retrieve
from personainsight.engine.retrieval.temporal import DEFAULTS
from personainsight.models.retrieval import Logic, QueryFilters
from personainsight.repositories import demo_data
from personainsight.repositories.changes import apply
from personainsight.repositories.database import ensure_demo_tables, owner_id
from personainsight.repositories.db_driver import is_database_error
from personainsight.repositories.local import LocalStore
from personainsight.services.site import Site
from personainsight.tools.registry import READ, invoke

from example.agent.planning import RetrievalLimits
from example.agent.runtime import Run, ask, guide
from example.api_start import check_api, ensure_api
from example.backend import configure_backend
from example.console import Console, terminal
from example.diagnostics import Diagnostics, check_db, database_error
from example.question_agent.agent import articles_from
from example.remote import RemoteContext, UserLookupError, connect_tools

QUESTIONS = [
    "昨天浏览了哪些文章？",
    "我对推荐提了什么要求？",
    "我选定记忆框架了吗？",
    "我近期的兴趣是什么？",
    "推荐几篇我感兴趣的推理文章。",
]
MENU = json.loads((DEMO_DATASETS / "fixtures/menu.json").read_text())


def input_path(value):
    """Prefer caller files, then resolve the original demo's sample paths."""
    path = Path(value)
    if not path.exists() and path.parts[:1] in (("fixtures",), ("user_data",)):
        return DEMO_DATASETS / path
    return path


def output(data):
    print(encode(data), flush=True)


def output_result(args, result):
    if args.command in ("10", "questions") and not args.details:
        compact = {"recommendations": result["recommendations"]}
        if result["stop_reason"]:
            compact["stop_reason"] = result["stop_reason"]
        result = compact
    output(result)


def memory_filters(a):
    return QueryFilters(
        memory_id=a.memory_id,
        knowledge_level=a.knowledge_level,
        profile_type=a.profile_type,
        source_type=a.source_type,
        status=None if a.include_history or a.memory_id else "active",
        **Logic.model_validate(a.logic).model_dump(exclude_none=True)
        if a.logic is not None
        else {},
    )


def memory_tool(a):
    args = {
        "filters": memory_filters(a).model_dump(mode="json", exclude_none=True),
        "start": a.start.isoformat() if a.start else None,
        "end": a.end.isoformat() if a.end else None,
        "fields": a.fields,
        "expand_sources": a.expand_sources,
    }
    if a.value:
        name = "search_memories"
        args.update(
            query=a.value,
            top_k=a.top_k or 5,
            temporal_mode=a.temporal_mode,
            half_life_days=a.half_life_days,
            time_weight=a.time_weight,
            min_score=a.min_score,
            behavior_weights=a.behavior_weights,
            sort_by=a.sort_by,
        )
    else:
        name = "query_user_data"
        args.update(
            limit=0 if a.stats_only else (a.top_k or 5),
            group_by=a.group_by,
            periods=a.periods,
        )
    return name, {k: v for k, v in args.items() if v is not None}


def agent_console(a):
    return Console(
        None if a.json else terminal,
        a.color,
        a.details,
        started_at=None if a.command == "demo" else a.started_at,
    )


def report_timing(a, result):
    if not (a.command.isdigit() or a.command in ("ask", "questions", "demo")):
        return
    elapsed = round((time.monotonic() - a.started_at) * 1000)
    if isinstance(result, dict):
        result.setdefault("timing_ms", {})["total"] = elapsed
    if a.json:
        return
    parts = [f"总耗时 {elapsed / 1000:.2f} 秒"]
    if isinstance(result, dict):
        times = result["timing_ms"]
        for key, label in (
            ("startup", "启动与准备"),
            ("first_output", "启动至首段回答"),
            ("retrieval", "检索与整理"),
            ("generation", "回答生成"),
        ):
            if key in times:
                parts.append(f"{label} {times[key] / 1000:.2f} 秒")
        if "planning_rounds" in times:
            Console(terminal, a.color).event(
                "检索分解",
                f"规划 {sum(times['planning_rounds']) / 1000:.2f} 秒 · 并行查询 {sum(times['retrieval_rounds']) / 1000:.2f} 秒 · 校验与整理 {times['assembly'] / 1000:.2f} 秒",
            )
    Console(terminal, a.color).event("耗时", " · ".join(parts))


async def remote_execute(a):
    async with connect_tools(a.tool_config, a.tool_mode, uid=a.uid) as call:
        state = None
        if a.user or a.dataset or a.command not in ("tool", "profile", "memories"):
            state = await call("get_agent_state", {})
            if a.uid is not None and state["uid"] != a.uid:
                raise PermissionError("服务返回的用户与请求工号不一致")
            if (a.user and ACCOUNTS.get(a.user, a.user) != state["uid"]) or (
                a.dataset and a.dataset != state["dataset"]
            ):
                raise PermissionError("当前令牌绑定的用户或数据集不匹配，请更换令牌")
        if a.command == "tool":
            return await call(a.value, a.args or {})
        if a.command == "profile":
            return await call("get_profile", {})
        if a.command == "memories":
            return await call(*memory_tool(a))

        guide_input = None
        if a.command in ("questions", "10"):
            path = (
                input_path(a.value)
                if a.value
                else DEMO_DATASETS / "fixtures/question_articles.json"
            )
            guide_input = (path, a.timeout)
            question = MENU[-1]
        else:
            question = MENU[int(a.command) - 1] if a.command.isdigit() else a.value
        if not question and a.command != "demo":
            raise ValueError("请输入问题")

        async def one(q):
            write = agent_console(a)
            context = RemoteContext(call, state)
            run = Run(
                None,
                context,
                q,
                a.level,
                "site" if guide_input else a.scope,
                write,
                limits=a.limits,
            )
            result = await run.workflow(guide_input)
            await context.verify()
            return result

        if a.command == "demo":
            return [dict(question=q, **await one(q)) for q in QUESTIONS]
        return await one(question)


def execute(site, a):
    write = agent_console(a)
    cmd = a.command
    if cmd == "tool":
        return asyncio.run(invoke(a.value, a.args or {}, site))
    if cmd == "sync":
        return site.sync(force=a.force)
    if cmd == "status":
        version = site.version()
        job = {"version": version, **site.sync_status(version)}
        job["deletions_pending"] = site.execute(
            "SELECT count(*) FROM spark_persona_core_memory_delete_task WHERE owner_id=%s AND completed_at IS NULL",
            (site.owner,),
        ).fetchone()[0]
        return job
    if cmd == "changes":
        return apply(site, json.loads(input_path(a.value).read_text())["items"])
    if cmd == "profile":
        return site.profiles()
    if cmd == "document":
        return site.document(a.value)
    if cmd == "memories":
        filters = memory_filters(a)
        return retrieve(
            site,
            filters,
            query=a.value or None,
            start=a.start,
            end=a.end,
            temporal_mode=a.temporal_mode or "semantic",
            half_life_days=a.half_life_days,
            time_weight=a.time_weight,
            limit=0 if a.stats_only else (a.top_k or 5),
            group_by=a.group_by,
            periods=a.periods,
            fields=a.fields,
            expand_sources=a.expand_sources,
            min_score=a.min_score if a.min_score is not None else 0,
            behavior_weights=a.behavior_weights,
            sort_by=a.sort_by or "relevance",
        )
    if cmd == "correct":
        return site.correct(a.value)
    if cmd == "revoke":
        return site.revoke(a.value)
    if cmd == "withdraw":
        return site.withdraw(a.value)
    if cmd == "personalization":
        if a.value not in ("on", "off"):
            raise ValueError("请输入 on 或 off")
        with site.write():
            site.set("personalization", a.value == "on")
        return {"personalization": site.get("personalization")}
    if cmd in ("events", "message"):
        data = json.loads(input_path(a.value).read_text())
        return (
            site.ingest_events(data["items"])
            if cmd == "events"
            else site.ingest_message(data)
        )
    if cmd == "demo" or cmd.isdigit():
        site.sync()
        site.engine.close()
    if cmd in ("questions", "10"):
        return asyncio.run(
            guide(
                site,
                input_path(a.value)
                if a.value
                else DEMO_DATASETS / "fixtures/question_articles.json",
                a.timeout,
                write=write,
                limits=a.limits,
                level=a.level,
            )
        )
    if cmd == "demo":
        return [
            dict(
                question=q,
                **asyncio.run(
                    ask(site, a.user, q, a.level, a.scope, write=write, limits=a.limits)
                ),
            )
            for q in QUESTIONS
        ]
    if cmd == "ask" or cmd.isdigit():
        q = MENU[int(cmd) - 1] if cmd.isdigit() else a.value
        if not q:
            raise ValueError("请输入问题")
        return asyncio.run(
            ask(
                site,
                a.user,
                q,
                a.level,
                a.scope,
                write=write,
                limits=a.limits,
            )
        )
    raise ValueError("未知命令")


def main(debug):
    p = argparse.ArgumentParser(description="2012 Mem0 用户记忆与画像")
    p.add_argument(
        "command",
        nargs="?",
        default="demo",
        choices=[
            "demo",
            "infer",
            "sync",
            "status",
            "worker",
            "worker-all",
            "changes",
            "profile",
            "tool",
            "document",
            "memories",
            "correct",
            "revoke",
            "withdraw",
            "personalization",
            "events",
            "message",
            "questions",
            "ask",
            "list",
            "preview",
            "check-db",
            "check-api",
            "start-api",
            "spark-sync",
            "seed-demo",
            "delete-demo",
            "ui",
        ]
        + [f"{i:02}" for i in range(1, 11)]
        + list("123456789"),
    )
    p.add_argument("value", nargs="?", default="")
    p.add_argument("--dataset", choices=["baseline", "extended"])
    p.add_argument("--user", help="本地用户；远程模式仅校验令牌绑定的用户")
    p.add_argument(
        "--uid", help="MCP 或 direct 查询的数字用户 ID，使用 extended 数据集"
    )
    modes = ("local", "mcp", "direct")
    p.add_argument(
        "--tool-mode",
        choices=modes,
        help="默认 local，mcp 连接远程 MCP，direct 直连远程 HTTP。命令行优先于配置文件",
    )
    p.add_argument(
        "--mcp-config",
        type=Path,
        help="远程工具连接配置，默认 example/mcp.toml",
    )
    p.add_argument("--args", type=json.loads, help="tool 命令的 JSON 对象参数")
    p.add_argument("--knowledge-level", choices=LEVELS)
    p.add_argument("--memory-id", help="memories 按已发布的记忆 ID 精确查询")
    p.add_argument("--profile-type", choices=PROFILE_TYPES.values())
    group = p.add_argument_group("memories 直接查询")
    group.add_argument("--start", type=date.fromisoformat, help="含起始日")
    group.add_argument("--end", type=date.fromisoformat, help="不含结束日")
    group.add_argument("--source-type")
    group.add_argument(
        "--include-history", action="store_true", help="包含过期等非当前事实"
    )
    group.add_argument("--temporal-mode", choices=DEFAULTS)
    group.add_argument("--half-life-days", type=int)
    group.add_argument("--time-weight", type=float)
    group.add_argument("--group-by", choices=("day", "week", "topic"))
    group.add_argument(
        "--stats-only", action="store_true", help="仅统计 Fact，不返回明细"
    )
    group.add_argument(
        "--periods", type=json.loads, help="对比时间段 JSON 数组，每段含 start 和 end"
    )
    group.add_argument(
        "--logic", type=json.loads, help="OR、IN、NOT 组合过滤 JSON 对象"
    )
    group.add_argument("--fields", nargs="+", help="明细返回字段")
    group.add_argument("--expand-sources", action="store_true")
    group.add_argument("--min-score", type=float)
    group.add_argument("--behavior-weights", type=json.loads, help="行为权重 JSON 对象")
    group.add_argument("--sort-by", choices=("relevance", "popularity"))
    group.add_argument("--top-k", type=int, choices=range(1, 21))
    p.add_argument("--level", type=int, choices=range(4), default=3)
    p.add_argument("--scope", choices=["auto", "site", "web"], default="auto")
    p.add_argument("--timeout", type=float, default=30)
    p.add_argument(
        "--audit-interval", type=float, default=os.getenv("MEM0_AUDIT_INTERVAL", "3600")
    )
    p.add_argument(
        "--interval", type=float, default=os.getenv("MEM0_WORKER_INTERVAL", "3")
    )
    p.add_argument("--port", type=int, default=DASHBOARD_PORT)
    add_w3id_argument(p)
    p.add_argument("--force", action="store_true")
    p.add_argument(
        "--json",
        action="store_true",
        help="输出结构化结果，关闭终端流式显示，导读默认只返回推荐和异常原因",
    )
    p.add_argument(
        "--color",
        choices=["auto", "always", "never"],
        default="auto",
        help="终端分色模式",
    )
    p.add_argument(
        "--details",
        action="store_true",
        help="额外打印完整工具返回及证据 ID，导读 JSON 包含上下文和统计",
    )
    p.add_argument(
        "--debug",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="在标准错误输出启动阶段、数据库连接参数和调用位置",
    )
    p.add_argument(
        "--yes", action="store_true", help="确认执行 delete-demo，默认仅预览"
    )
    p.add_argument(
        "--restart", action="store_true", help="强制重启本项目托管的本机 API"
    )
    a = p.parse_args()
    if a.restart and a.command != "start-api":
        p.error("--restart 仅用于 start-api")
    if a.command == "check-api":
        if not check_api(print):
            raise SystemExit(1)
        return
    if a.w3ids is not None and (
        a.command != "spark-sync" or a.value or a.user is not None
    ):
        p.error("--w3id 仅用于 spark-sync，不能与数字 UID 或 --user 同用")
    a.started_at = debug.start
    remote_capable = a.command.isdigit() or a.command in (
        "ask",
        "questions",
        "demo",
        "profile",
        "memories",
        "tool",
    )
    if not remote_capable and a.tool_mode in ("direct", "mcp"):
        p.error("此命令不支持远程工具调用")
    a.tool_config = {}
    if remote_capable:
        explicit_config = a.mcp_config is not None
        a.mcp_config = (
            Path(os.getenv("PERSONA_DEMO_CALLER_DIR", ".")) / a.mcp_config
            if explicit_config
            else ROOT / "example/mcp.toml"
        )
        if explicit_config or a.mcp_config.exists():
            with a.mcp_config.open("rb") as config:
                a.tool_config = tomllib.load(config)
    a.limits = RetrievalLimits.model_validate(a.tool_config.get("context_agent", {}))
    a.tool_mode = a.tool_mode or a.tool_config.get("tool_mode", "local")
    if a.uid is not None:
        if (
            a.tool_mode not in ("mcp", "direct")
            or a.user is not None
            or a.dataset == "baseline"
        ):
            p.error("--uid 仅用于 MCP 或 direct 的 extended 查询，不能与 --user 同用")
        if not (a.uid.isascii() and a.uid.isdecimal() and len(a.uid) <= 19):
            p.error("--uid 需要 1 至 19 位数字")
    if a.tool_mode not in modes:
        p.error("配置文件 tool_mode 只支持 local、mcp 或 direct")
    if a.tool_mode == "local":
        if a.user is not None and a.user not in ACCOUNTS:
            p.error("本地用户仅支持 zhang 或 yi")
        a.user = a.user or "zhang"
    if a.command == "tool" and a.value not in READ:
        p.error("请选择只读工具：" + ", ".join(sorted(READ)))
    if a.args is not None and (a.command != "tool" or not isinstance(a.args, dict)):
        p.error("--args 仅用于 tool，必须为 JSON 对象")
    if a.yes and (a.command != "delete-demo" or "--yes" not in sys.argv[1:]):
        p.error("--yes 仅用于 delete-demo")
    if a.command in ("seed-demo", "delete-demo") and a.value:
        p.error("请使用 --user 和 --dataset 指定示例范围")
    debug.enabled = flag("MEM0_DEMO_DEBUG", False) if a.debug is None else a.debug
    if a.tool_mode == "local":
        debug.describe(a.command)
    if a.command == "check-db":
        return check_db(debug)
    ranking = (
        a.temporal_mode is not None
        or a.time_weight is not None
        or a.half_life_days is not None
        or a.min_score is not None
        or a.behavior_weights is not None
        or a.sort_by
    )
    aggregation = a.group_by or a.stats_only or a.periods is not None
    if a.memory_id is not None and (
        a.command != "memories" or a.value or a.start or a.end or a.logic or aggregation
    ):
        p.error(
            "--memory-id 仅适用于 memories 单条查询，不能与查询词、日期、逻辑过滤或统计混用"
        )
    if a.command != "memories" and (
        aggregation
        or a.fields
        or a.expand_sources
        or a.logic is not None
        or ranking
        or a.start
        or a.end
        or a.source_type
        or a.include_history
        or a.top_k
    ):
        p.error("直接检索参数只用于 memories，ask 由 Context Agent 自主选择")
    if ranking and not a.value.strip():
        p.error("排序和分数阈值需要 memories 查询词")
    if aggregation and (a.value or a.knowledge_level != "fact"):
        p.error("统计仅限无查询词的 --knowledge-level fact 精确查询")
    if a.stats_only and a.top_k:
        p.error("--stats-only 与 --top-k 互斥")
    if a.command == "list":
        for n, q in enumerate(MENU, 1):
            print(f"{n:02} {q}")
        return
    if a.command == "preview":
        return output(
            articles_from(
                json.loads(
                    (DEMO_DATASETS / "fixtures/question_articles.json").read_text()
                )
            )
        )
    if a.command == "ui":
        os.execl(str(ROOT / "scripts/dev/run_stack.sh"), "run_stack.sh", str(a.port))

    def progress(message):
        if debug.enabled:
            debug.log(message)
        else:
            print(message, file=sys.stderr, flush=True)

    if a.tool_mode != "local":
        debug.log(f"远程站内工具模式={a.tool_mode} 配置={a.mcp_config}")
        if a.command not in ("profile", "memories", "tool"):
            configure(agent_only=True)
        result = asyncio.run(remote_execute(a))
        report_timing(a, result)
        if a.json or a.command in ("profile", "memories", "tool"):
            output_result(a, result)
        if isinstance(result, dict) and result.get("model_count") == 0:
            raise SystemExit(1)
        return

    if a.command == "spark-sync":
        from personainsight.cli.spark_sync import run as sync_spark
        from personainsight.workers.diagnostics import diagnostic

        if "--user" in sys.argv or any(v.startswith("--user=") for v in sys.argv):
            p.error("spark-sync 请使用位置参数指定数字 UID")
        configure()
        ensure_demo_tables(progress)
        try:
            raise SystemExit(
                sync_spark(a.value, a.force, progress, debug.enabled, w3ids=a.w3ids)
            )
        except ValueError:
            raise
        except Exception as exc:
            raise RuntimeError(
                diagnostic(exc, "扫描 Spark 来源", debug.enabled)
            ) from exc

    if a.command in ("seed-demo", "delete-demo"):
        dataset = a.dataset or "extended"
        tenant = os.getenv("MEM0_TENANT", "demo")
        namespace = digest([tenant, dataset, None])
        uid = ACCOUNTS[a.user]
        progress(f"租户={tenant} 用户={a.user} 数据集={dataset}")
        if a.command == "delete-demo":
            count = demo_data.remove(
                owner_id(namespace, uid), uid, dataset == "extended", a.yes, progress
            )
            if a.yes:
                progress(f"已删除 {count} 条示例源记录")
            else:
                progress(f"预览：将删除 {count} 条示例源记录，确认后加 --yes 执行")
            return
        ensure_demo_tables(progress)
        store = LocalStore(
            namespace,
            a.user,
            extended=dataset == "extended",
            progress=progress,
            restore_demo=True,
        )
        store.db.close()
        return
    debug.log("校验模型配置和后端配置")
    configure()
    remote = bool(os.getenv("MEM0_SERVER_URL"))
    if remote or a.command == "start-api":
        configure_backend()
    ensure_demo_tables(progress, upgrade_v4=a.command == "start-api")
    if a.command.isdigit() or a.command in (
        "start-api",
        "demo",
        "ask",
        "sync",
        "profile",
        "tool",
        "memories",
        "infer",
        "worker",
        "worker-all",
        "questions",
    ):
        if remote or a.command == "start-api":
            ensure_api(
                progress,
                debug=debug.enabled,
                restart=a.restart,
                refresh=a.command == "start-api",
            )
        else:
            debug.log("本地模式：直接使用记忆 SDK，无需启动 HTTP API")
        if a.command == "start-api":
            bootstrap_admin(progress)
            return
    if a.command in ("worker", "worker-all"):
        from personainsight.workers.scheduler import serve

        only = None
        if a.command == "worker":
            only = (a.user, a.dataset or "baseline")
            site = Site(*only, progress=progress)
            site.engine.close()
            site.db.close()
        return serve(a.interval, a.audit_interval, only)
    if a.command == "infer":
        from example.experiment import evaluate_native

        return output(evaluate_native())
    debug.log("初始化 Site，检查用户状态及示例数据")
    site = Site(
        a.user,
        a.dataset or ("extended" if a.command.isdigit() else "baseline"),
        progress=progress,
    )
    try:
        debug.log("用户状态已就绪，开始执行业务命令")
        result = execute(site, a)
        report_timing(a, result)
        if a.json or not (
            a.command.isdigit() or a.command in ("ask", "demo", "questions")
        ):
            output_result(a, result)
        if isinstance(result, dict) and result.get("model_count") == 0:
            raise SystemExit(1)
    finally:
        site.engine.close()
        site.db.close()


def run(inherited=(), *, started_at=None):
    debug = Diagnostics(inherited)
    if started_at is not None:
        debug.start = started_at
    try:
        main(debug)
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as exc:  # noqa: BLE001 - report nested MCP failures at CLI boundary
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        debug.failure(exc)
        if (
            isinstance(exc, httpx.HTTPStatusError)
            and exc.response.status_code in (401, 403)
            and (
                exc.request.url.path.endswith("/mcp")
                or "/api/v1/tools/" in exc.request.url.path
            )
        ):
            print(
                "远程工具鉴权失败，请检查令牌、工具授权和服务端 MCP_ALLOWED_HOSTS",
                file=sys.stderr,
            )
        elif isinstance(exc, UserLookupError):
            print(str(exc), file=sys.stderr)
        elif is_database_error(exc):
            print(type(exc).__name__, database_error(exc), file=sys.stderr)
            if not debug.enabled:
                print(
                    "在项目根目录运行 bash example/run_demo.sh check-db --debug 查看连接配置和驱动版本。",
                    file=sys.stderr,
                )
        elif (
            isinstance(exc, httpx.HTTPStatusError)
            and exc.response.status_code == 401
            and exc.request.url.path.startswith("/site/")
        ):
            print(
                "后端鉴权失败（401）。请核对 .env 的 MEM0_SERVER_URL 和 MEM0_SERVER_KEY。本机 Compose 需有 Docker 查询权限及 .runtime/compose/state/server.key 读取权限。",
                file=sys.stderr,
            )
        else:
            print(type(exc).__name__, str(exc)[:500], file=sys.stderr)
        raise SystemExit(1)
