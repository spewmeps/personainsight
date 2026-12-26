"""CLI. Only explicit producer commands and the walkthrough create memories."""

import argparse
import asyncio
import json
import os
import sys
from datetime import date
from pathlib import Path

import httpx
from personainsight.cli.bootstrap_admin import bootstrap_admin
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
from personainsight.engine.retrieval import Filters, retrieve
from personainsight.engine.retrieval.temporal import DEFAULTS
from personainsight.models.retrieval import Logic
from personainsight.repositories import demo_data
from personainsight.repositories.changes import apply
from personainsight.repositories.database import ensure_demo_tables, owner_id
from personainsight.repositories.db_driver import is_database_error
from personainsight.repositories.local import LocalStore
from personainsight.services.site import Site

from example.agent.runtime import ask, guide
from example.api_start import ensure_api
from example.backend import configure_backend
from example.console import Console, terminal
from example.diagnostics import Diagnostics, check_db, database_error
from example.question_agent.agent import articles_from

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


def execute(site, a):
    write = None if a.json else Console(terminal, a.color, a.details)
    cmd = a.command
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
        filters = Filters(
            knowledge_level=a.knowledge_level,
            profile_type=a.profile_type,
            source_type=a.source_type,
            status=None if a.include_history else "active",
            **Logic.model_validate(a.logic).model_dump(exclude_none=True)
            if a.logic is not None
            else {},
        )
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
                level=a.level,
            )
        )
    if cmd == "demo":
        return [
            dict(
                question=q,
                **asyncio.run(ask(site, a.user, q, a.level, a.scope, write=write)),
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
    p.add_argument("--user", choices=ACCOUNTS, default="zhang")
    p.add_argument("--knowledge-level", choices=LEVELS)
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
    p.add_argument("--force", action="store_true")
    p.add_argument(
        "--json", action="store_true", help="输出完整结构化结果，关闭终端流式显示"
    )
    p.add_argument(
        "--color",
        choices=["auto", "always", "never"],
        default="auto",
        help="终端分色模式",
    )
    p.add_argument(
        "--details", action="store_true", help="额外打印完整工具返回及证据 ID"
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
    a = p.parse_args()
    if a.yes and (a.command != "delete-demo" or "--yes" not in sys.argv[1:]):
        p.error("--yes 仅用于 delete-demo")
    if a.command in ("seed-demo", "delete-demo") and a.value:
        p.error("请使用 --user 和 --dataset 指定示例范围")
    debug.enabled = flag("MEM0_DEMO_DEBUG", False) if a.debug is None else a.debug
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

    if a.command == "spark-sync":
        from personainsight.cli.spark_sync import run as sync_spark
        from personainsight.workers.diagnostics import diagnostic

        if "--user" in sys.argv or any(v.startswith("--user=") for v in sys.argv):
            p.error("spark-sync 请使用位置参数指定数字 UID")
        configure()
        ensure_demo_tables(progress)
        try:
            raise SystemExit(sync_spark(a.value, a.force, progress, debug.enabled))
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
    ensure_demo_tables(progress)
    if a.command.isdigit() or a.command in (
        "start-api",
        "demo",
        "ask",
        "sync",
        "profile",
        "memories",
        "infer",
        "worker",
        "worker-all",
        "questions",
    ):
        if remote or a.command == "start-api":
            ensure_api(progress, debug=debug.enabled)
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
        if a.json or not (
            a.command.isdigit() or a.command in ("ask", "demo", "questions")
        ):
            output(result)
        if isinstance(result, dict) and result.get("model_count") == 0:
            raise SystemExit(1)
    finally:
        site.engine.close()
        site.db.close()


def run(inherited=()):
    debug = Diagnostics(inherited)
    try:
        main(debug)
    except KeyboardInterrupt:
        raise SystemExit(130)
    except Exception as exc:  # noqa: BLE001 - report nested MCP failures at CLI boundary
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        debug.failure(exc)
        if is_database_error(exc):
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
