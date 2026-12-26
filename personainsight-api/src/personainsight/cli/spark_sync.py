"""One foreground Spark scan. Each user has an independent publication transaction."""

import os
from contextlib import closing
from time import monotonic, time

from personainsight.core.config import encode
from personainsight.repositories.database import transaction
from personainsight.services.site import Site
from personainsight.workers import spark
from personainsight.workers.diagnostics import Issues, diagnostic


def record(tenant, uid, started, result):
    with transaction() as cur:
        cur.execute(
            """INSERT INTO spark_persona_core_schedule_execution
            (tenant_id,user_id,dataset,source_kind,state,started_at,finished_at,version,error_message,details)
            VALUES (%s,%s,'extended','manual_spark',%s,%s,%s,%s,%s,%s)""",
            (
                tenant,
                uid,
                result["state"],
                started,
                time(),
                result.get("version"),
                result.get("error"),
                encode(
                    {
                        k: result[k]
                        for k in ("changes", "skipped", "issues")
                        if k in result
                    }
                ),
            ),
        )


def preview(progress):
    progress(f"扫描 {spark.PROFILE} 和 {spark.FEED} 的待同步用户")
    with transaction() as cur:
        plan = spark.pending_counts(cur)
    users = [key for key, *_ in plan]
    total = sum(profiles + feeds for _, _, profiles, feeds in plan)
    progress(f"待同步清单（扫描时统计）共 {len(users)} 个用户，{total} 条记录")
    for user, _, profiles, feeds in plan:
        progress(
            f"  uid={user} 画像 {profiles} 条，行为 {feeds} 条，合计 {profiles + feeds} 条"
        )
    return users


def run(uid, full, progress, debug):
    tenant = os.getenv("MEM0_TENANT", "demo")
    if not spark.enabled(tenant):
        raise ValueError("请核对 MEM0_TENANT 与 MEM0_SOURCE_TENANT")
    if uid and (
        not uid.isascii()
        or not uid.isdecimal()
        or len(uid) > 19
        or int(uid) > 2**63 - 1
    ):
        raise ValueError("请指定有效的数字 UID")
    if full and not uid:
        raise ValueError("--force 需要指定单个 UID")
    begin = monotonic()
    if uid:
        users = [str(int(uid))]
    else:
        users = preview(progress)
    failed = skipped = 0
    for pos, user in enumerate(users, 1):
        started = time()
        label = f"[{pos}/{len(users)}] uid={user}"
        clock = monotonic()

        def report(message, prefix=label):
            progress(f"{prefix} {message}")

        issues = Issues(report, debug)
        phase = f"读取 {spark.PROFILE} 和 {spark.FEED}"
        progress(f"{label} {phase}")
        try:
            staged = spark.stage(tenant, user, initial=full, issues=issues)
            if staged is False:
                result = {"state": "failed", "error": "没有可发布的有效来源"}
            else:
                report("来源暂存已提交" if staged else "无新增暂存，检查已有同步任务")
                phase = "同步、发布及回写 is_flash"
                progress(f"{label} {phase}")
                site = Site(user, "extended")
                with closing(site.db), closing(site.engine):
                    result = site.sync(force=full, report=report)
        except Exception as exc:  # noqa: BLE001 - isolate each user's failure
            result = {"state": "failed", "error": diagnostic(exc, phase, debug)}
        result = issues.result(result)
        skipped += issues.count
        failed += result["state"] != "succeeded"
        progress(
            f"{label} {result['state']} 耗时 {monotonic() - clock:.2f} 秒，跳过 {issues.count} 条 {result.get('error') or ''}"
        )
        try:
            record(tenant, user, started, result)
        except Exception as exc:  # noqa: BLE001 - history failure must not stop subsequent users
            progress(diagnostic(exc, "保存执行记录失败", debug))
            if result["state"] == "succeeded":
                failed += 1
        progress(f"用户进度 {pos}/{len(users)}（{pos / len(users):.1%}）")
    progress(
        f"处理 {len(users)} 个用户，成功 {len(users) - failed} 个，异常或部分完成 {failed} 个，"
        f"跳过 {skipped} 条，耗时 {monotonic() - begin:.2f} 秒"
    )
    return 1 if failed else 0


def main():
    """Container entry point without the demo dataset or its optional dependencies."""
    import argparse
    import sys

    from personainsight.core.config import configure
    from personainsight.repositories.database import ensure_demo_tables

    parser = argparse.ArgumentParser(
        description="手动同步 Spark 画像与行为，默认处理全部待同步用户"
    )
    parser.add_argument("uid", nargs="?", default="", help="单个数字 UID")
    parser.add_argument(
        "--force", action="store_true", help="重新读取指定用户的全部来源"
    )
    parser.add_argument("--debug", action="store_true", help="输出详细的异常调用位置")
    args = parser.parse_args()

    def progress(message):
        print(message, file=sys.stderr, flush=True)

    configure()
    try:
        ensure_demo_tables(progress)
        return run(args.uid, args.force, progress, args.debug)
    except ValueError as exc:
        progress(str(exc))
    except Exception as exc:  # noqa: BLE001 - avoid exposing the DSN
        progress(diagnostic(exc, "扫描 Spark 来源", args.debug))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
