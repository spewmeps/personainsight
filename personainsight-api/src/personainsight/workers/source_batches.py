"""Stage scheduled Spark inputs before model windows, under the existing owner lease."""

import logging
from concurrent.futures import ThreadPoolExecutor
from time import time

from personainsight.repositories.database import transaction
from personainsight.workers import execution, spark
from personainsight.workers.diagnostics import Issues, diagnostic

log = logging.getLogger(__name__)


def candidates(tenant, policy):
    daily = policy.daily
    with transaction() as cur:
        cur.execute(
            """SELECT q.owner_id,q.user_id,q.batch_id IS NOT NULL
            FROM spark_persona_core_schedule_queue q
            WHERE q.tenant_id=%s AND q.dataset='extended' AND q.state='queued'
              AND q.source_kind IN ('spark','bootstrap') AND q.priority_level>=2
              AND coalesce(q.signal_key,'')<>'raw-ready' AND q.retry_at<=%s
              AND ((q.priority_level>=5 AND %s) OR (q.priority_level<5 AND %s))
              AND NOT EXISTS (SELECT 1 FROM spark_persona_core_schedule_lease l WHERE l.owner_id=q.owner_id)
            ORDER BY q.retry_at,q.priority_level,q.due_at NULLS LAST,q.group_no,q.activity DESC,q.owner_id
            LIMIT %s""",
            (
                tenant,
                time(),
                policy.initialization.enabled,
                daily.enabled,
                daily.source_workers * daily.users_per_worker,
            ),
        )
        return cur.fetchall()


def stage_one(tenant, row, retry_seconds):
    owner, uid, initial = row

    def stage(run):
        # A foreground request may have finished this job since the round began.
        with transaction() as cur:
            cur.execute(
                """SELECT 1 FROM spark_persona_core_schedule_queue
                WHERE owner_id=%s AND state='queued' AND priority_level>=2
                  AND source_kind IN ('spark','bootstrap') AND coalesce(signal_key,'')<>'raw-ready'""",
                (owner,),
            )
            if not cur.fetchone():
                return {"state": "superseded"}
        issues = Issues()
        staged = spark.stage(tenant, uid, initial=initial, issues=issues)
        if staged is False:
            return issues.result({"state": "failed", "error": "没有可发布的有效来源"})
        # Do not mark a replacement job if this lease expired while reading.
        with transaction() as cur:
            cur.execute(
                """UPDATE spark_persona_core_schedule_queue SET signal_key='raw-ready'
                WHERE owner_id=%s AND state='queued' AND source_kind IN ('spark','bootstrap')
                AND EXISTS (SELECT 1 FROM spark_persona_core_schedule_lease
                  WHERE execution_id=%s AND expires_at>%s)""",
                (owner, run, time()),
            )
        return issues.result({"state": "succeeded"})

    result = execution.execute(tenant, uid, "source_sync", stage)
    if result["state"] == "failed":
        with transaction() as cur:
            cur.execute(
                """UPDATE spark_persona_core_schedule_queue SET retry_at=%s
                WHERE owner_id=%s AND state='queued' AND priority_level>=2
                AND coalesce(signal_key,'')<>'raw-ready'""",
                (time() + retry_seconds, owner),
            )
    return result["state"]


def run(tenant, policy, cancelled):
    if policy.stopped or not spark.enabled(tenant):
        return
    rows = candidates(tenant, policy)
    workers = policy.daily.source_workers

    def batch(chunk):
        for row in chunk:
            if cancelled():
                break
            try:
                stage_one(tenant, row, policy.daily.scan_minutes * 60)
            except Exception as exc:  # noqa: BLE001 - isolate one source read
                log.error("原始数据同步失败 %s", diagnostic(exc))

    # Stripe by UID so even a partial last round uses the available workers.
    if rows:
        with ThreadPoolExecutor(workers, thread_name_prefix="source-sync") as pool:
            list(
                pool.map(
                    batch, (rows[n::workers] for n in range(min(workers, len(rows))))
                )
            )
