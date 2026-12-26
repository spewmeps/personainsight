"""Bind the generic worker to the openGauss outbox and site synchronization."""

import fcntl
import os
import signal
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import copy
from dataclasses import asdict
from threading import Event
from time import monotonic, time

from personainsight.core.config import ACCOUNTS, digest, encode
from personainsight.core.credentials import RUNTIME
from personainsight.repositories.database import connect, owner_id, transaction
from personainsight.services.site import Site
from personainsight.workers import execution, spark
from personainsight.workers.backlog import enqueue_due, record_scan
from personainsight.workers.diagnostics import Issues, diagnostic
from personainsight.workers.pools import Resources
from personainsight.workers.runner import Task, run


class SyncQueue:
    def __init__(self, resources, only=None):
        self.resources = resources
        self.tenant = os.getenv("MEM0_TENANT", "demo")
        self.poll = not only and spark.enabled(self.tenant)
        self.next_scan = 0
        self.pulls = {}
        self.prefix = digest([self.tenant, "extended", None])
        self.registry = {
            owner_id(digest([self.tenant, dataset, None]), uid): (user, dataset)
            for dataset in ("baseline", "extended")
            for user, uid in ACCOUNTS.items()
            if not only or only == (user, dataset)
        }

    def discover(self):
        with transaction() as cur:
            if self.poll and monotonic() >= self.next_scan:
                started = time()
                enqueue_due(cur, self.tenant)
                if not self.next_scan:
                    cur.execute(
                        "SELECT owner_id FROM spark_persona_core_sync_user_state WHERE key='spark_keys' AND owner_id LIKE %s",
                        (self.prefix + ":%",),
                    )
                    for (key,) in cur:
                        self.registry.setdefault(key, (key.split(":")[1], "extended"))
                pending = spark.pending(cur)
                for uid, priority in pending:
                    key = owner_id(self.prefix, uid)
                    self.registry.setdefault(key, (uid, "extended"))
                    self.pulls[key] = (priority, monotonic())
                record_scan(
                    cur,
                    self.tenant,
                    started,
                    spark.INTERVAL,
                    source_pending=len(pending),
                )
                self.next_scan = monotonic() + spark.INTERVAL
            if not self.registry:
                return []
            cur.execute(
                """SELECT s.owner_id,coalesce(p.priority,2),p.changed_at
              FROM spark_persona_core_sync_user_state s LEFT JOIN spark_persona_core_sync_pending_user p ON p.owner_id=s.owner_id
              WHERE s.key='instance' AND s.owner_id IN %s
              ORDER BY 2,p.changed_at NULLS LAST,s.owner_id""",
                (tuple(self.registry),),
            )
            tasks = [
                (key, rank, stamp) for key, rank, stamp in cur if key not in self.pulls
            ]
            tasks.extend(
                (key, rank, ("spark", token))
                for key, (rank, token) in self.pulls.items()
            )
            return sorted(tasks, key=lambda row: row[1])

    def execute(self, task):
        if self.registry[task.key][1] == "extended" and spark.enabled(self.tenant):
            return execution.execute(
                self.tenant,
                task.key.split(":")[1],
                "spark",
                lambda run: self._execute(task, run),
            )
        return self._execute(task)

    def _execute(self, task, run=None):
        issues = Issues()
        try:
            result = self._sync(task, issues, run)
        except Exception as exc:  # noqa: BLE001 - isolate users during one-shot scans
            result = {"state": "error", "error": diagnostic(exc)}
        return issues.result(result)

    def _sync(self, task, issues, run):
        user, dataset = self.registry[task.key]
        pulled = False
        if isinstance(task.stamp, tuple) and task.stamp[0] == "spark":
            pulled = spark.stage(self.tenant, task.key.split(":")[1], issues=issues)
            if pulled is False:
                return {"state": "failed", "error": "没有可发布的有效来源"}
        site = Site(user, dataset)
        with closing(site.db), closing(site.engine):
            try:
                if pulled:
                    # A fresh ten-minute scan reopens a previously exhausted retry budget.
                    site.execute(
                        """UPDATE spark_persona_core_sync_task SET state='queued',attempt_count=0,next_retry_at=0,error_message=NULL
                        WHERE owner_id=%s AND version=%s AND state='failed'""",
                        (site.owner, site.version()),
                    )
                resources = copy(self.resources) if run else self.resources
                if run:
                    resources.lease_id = run
                return site.sync(
                    automatic=True,
                    audit=task.audit,
                    resources=resources,
                    priority=task.priority,
                )
            except Exception as exc:  # noqa: BLE001 - isolate job and database failures
                job = site.job()
                if job["state"] not in ("retry_wait", "failed", "superseded"):
                    job["state"] = "error"
                return {**job, "error": diagnostic(exc)}

    def describe(self, task, result):
        if not task:
            return result
        user, dataset = self.registry[task.key]
        return {
            "user": user,
            "dataset": dataset,
            "priority": task.priority,
            "audit": task.audit,
            **result,
        }

    def report(self, task, result):
        if (
            task
            and task.key in self.pulls
            and task.stamp == ("spark", self.pulls[task.key][1])
        ):
            # Staged work now has a durable pending row. Invalid input stays dirty.
            self.pulls.pop(task.key)
        print(encode(self.describe(task, result)), flush=True)


def sweep(audit=False):
    with (
        Resources() as resources,
        ThreadPoolExecutor(resources.limits.subjects) as pool,
    ):
        queue = SyncQueue(resources)
        tasks = [Task(*row, audit) for row in queue.discover()]
        for task, result in zip(tasks, pool.map(queue.execute, tasks), strict=True):
            yield queue.describe(task, result)


def serve(interval=3, audit_interval=3600, only=None):
    if not only and os.getenv("MEM0_PROFILE_SCHEDULER") == "1":
        from personainsight.workers.dispatch import serve as serve_profiles

        return serve_profiles()
    stop = Event()
    wake = Event()

    def shutdown(*_):
        stop.set()
        wake.set()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    with Resources() as resources, closing(connect()) as leader:
        queue = SyncQueue(resources, only)
        leader.autocommit = True
        with leader.cursor() as c:
            c.execute("SELECT pg_try_advisory_lock(2014,hashtext(%s))", (queue.tenant,))
            if not c.fetchone()[0]:
                raise SystemExit("当前租户已有 Worker 在运行")
        with (RUNTIME / f"worker-{digest(queue.tenant)}.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise SystemExit("当前租户已有 Worker 在运行") from None
            print(
                encode(
                    {
                        "state": "started",
                        "limits": asdict(resources.limits),
                        "interval": interval,
                        "source_interval": spark.INTERVAL if queue.poll else None,
                        "audit_interval": audit_interval,
                    }
                ),
                flush=True,
            )
            run(
                queue.discover,
                queue.execute,
                queue.report,
                stop,
                wake=wake,
                workers=resources.limits.subjects,
                interval=interval,
                audit_interval=audit_interval,
            )


if __name__ == "__main__":
    import sys

    if "--standalone" in sys.argv:
        from personainsight.cli.worker_service import main

        raise SystemExit(main())

    from personainsight.core.config import configure

    configure()
    serve(
        float(os.getenv("MEM0_WORKER_INTERVAL", "3")),
        float(os.getenv("MEM0_AUDIT_INTERVAL", "3600")),
    )
