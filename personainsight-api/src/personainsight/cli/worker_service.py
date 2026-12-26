"""Preflight and foreground entry for the standalone scheduler."""

import logging
import os
import sys
from contextlib import closing
from datetime import datetime, timedelta
from time import monotonic
from zoneinfo import ZoneInfo

from personainsight.cli.worker import READY
from personainsight.core.config import configure
from personainsight.repositories.database import (
    connect,
    ensure_demo_tables,
    transaction,
)
from personainsight.workers import dispatch, spark
from personainsight.workers.diagnostics import diagnostic


def report(message):
    print(message, flush=True)


def scanned(worker):
    policy = worker.p
    now = datetime.now(ZoneInfo(policy.timezone))
    due = now + timedelta(seconds=max(0, worker.next_scan - monotonic()))
    state = (
        f"已就绪 租户={worker.tenant} 策略版本={worker.revision} "
        f"初始化={policy.initialization.enabled} 日常同步={policy.daily.enabled} "
        f"并发={policy.model.max_concurrency} 扫描间隔={policy.daily.scan_minutes} 分钟 "
        f"预计下次扫描={due.isoformat(timespec='seconds')}"
    )
    temp = READY.with_suffix(f".{os.getpid()}.tmp")
    temp.write_text(f"{os.getpid()} {state}")
    temp.replace(READY)
    report(state)


def run():
    debug = "--debug" in sys.argv
    once = "--once" in sys.argv
    tenant = os.getenv("MEM0_TENANT", "demo")
    if debug:
        report(
            f"解释器={sys.executable} 租户={tenant} 模式={'一次同步' if once else '定时调度'}"
        )
    configure()
    ensure_demo_tables(report)
    if spark.enabled(tenant):
        with transaction() as cur:
            for table, fields in [
                (spark.PROFILE, "w3id,name,portrait_data,last_login_time"),
                (spark.FEED, "id,type,uni_entity_id,entity_context"),
            ]:
                report(f"检查来源表 {table}")
                cur.execute(
                    f"SELECT uid,update_time,del_flag,is_flash,xmin,{fields} FROM {table} LIMIT 0"
                )
    elif once:
        raise SystemExit("Spark 未启用，请核对 MEM0_TENANT 与 MEM0_SOURCE_TENANT")
    else:
        report("当前租户未启用 Spark 来源，仅处理本地任务")
    if once:
        from personainsight.cli.spark_sync import run as sync

        with closing(connect()) as db:
            db.autocommit = True
            with db.cursor() as cur:
                cur.execute("SELECT pg_try_advisory_lock(2014,hashtext(%s))", (tenant,))
                if not cur.fetchone()[0]:
                    raise SystemExit("该租户已有调度器，取消一次同步")
            return sync("", False, report, debug)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")
    logging.getLogger(dispatch.__name__).setLevel(
        logging.INFO if debug else logging.WARNING
    )
    # APScheduler otherwise prints unsanitized exception payloads before the listener.
    logging.getLogger("apscheduler.executors").setLevel(logging.CRITICAL)
    report("启动画像调度器和执行器，正在首次扫描")
    dispatch.serve(on_scan=scanned)
    return 0


def main():
    try:
        return run()
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - sanitize driver errors
        if isinstance(exc, ValueError) and str(exc).startswith(
            ("缺少配置 ", "远程接口需要 ")
        ):
            report(str(exc))
        report(diagnostic(exc, "Worker 启动或运行失败", "--debug" in sys.argv))
        return 1
