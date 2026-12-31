"""APScheduler clock + durable openGauss outbox. One coordinator per tenant."""

import logging
import os
import signal
from collections import Counter, deque
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Event, Lock
from time import monotonic, sleep, time
from types import SimpleNamespace

from apscheduler.events import EVENT_JOB_ERROR
from apscheduler.schedulers.background import BackgroundScheduler

from personainsight.core.config import ACCOUNTS, configure, encode, number
from personainsight.observability.telemetry import tracer
from personainsight.repositories.database import connect, transaction
from personainsight.services.site import DeferredCall, Site
from personainsight.workers import backlog, policy, policy_store, source_batches, spark
from personainsight.workers.diagnostics import Issues, diagnostic, schedule_step
from personainsight.workers.execution import admission
from personainsight.workers.pools import Resources

log = logging.getLogger(__name__)
progress = log.getChild("progress")


@dataclass
class Work:
    owner: str
    uid: str
    data: str
    rank: int
    batch: str | None
    first: float
    due: float | None
    attempts: int
    kind: str
    lane: str
    run: int = 0
    calls: int = 0
    worker_index: int = 0

    @property
    def init(self):
        return self.rank >= 5


class Meter:
    """Run independent summaries serially inside each subject slot. No hidden queue."""

    def __init__(self, dispatcher, work):
        self.d = dispatcher
        self.w = work

    def submit(self, priority, fn, *args, estimated_tokens=0):
        result = Future()
        try:
            self.d.reserve(self.w, estimated_tokens)
            result.set_result(fn(*args))
        except Exception as exc:  # noqa: BLE001 - transfer the callable failure to its Future
            result.set_exception(exc)
        return result


def limits(p, now):
    dt = datetime.fromtimestamp(now, UTC)
    daily, urgent = p.window(False, dt)
    init, _ = p.window(True, dt)
    return daily, init, urgent


def recover(cur, tenant, now=None):
    # A completed or replaced execution cannot acknowledge a newer claim.
    admission(cur, tenant)
    cutoff = now if now is not None else 1e30
    cur.execute(
        """UPDATE spark_persona_core_schedule_execution SET state='interrupted',finished_at=%s
      WHERE tenant_id=%s AND state='running' AND NOT EXISTS
      (SELECT 1 FROM spark_persona_core_schedule_lease l WHERE l.execution_id=spark_persona_core_schedule_execution.id AND l.expires_at>%s)""",
        (time(), tenant, cutoff),
    )
    cur.execute(
        "DELETE FROM spark_persona_core_schedule_lease WHERE tenant_id=%s AND expires_at<=%s",
        (tenant, cutoff),
    )
    cur.execute(
        """UPDATE spark_persona_core_schedule_queue SET state='queued' WHERE tenant_id=%s AND state='running'
        AND NOT EXISTS (SELECT 1 FROM spark_persona_core_schedule_lease l WHERE l.owner_id=spark_persona_core_schedule_queue.owner_id)""",
        (tenant,),
    )


def choose_lane(available, weights, credit):
    if "safety" in available:
        return "safety"
    for lane in policy.LANES:
        if lane not in available:
            credit[lane] = 0
        else:
            credit[lane] += weights[lane]
    lane = max(available, key=lambda n: credit[n])
    credit[lane] -= sum(weights[k] for k in available)
    return lane


class Dispatcher:
    def __init__(self, tenant, p, resources):
        self.tenant, self.p, self.resources = tenant, p, resources
        self.credit = Counter()
        self.guard = Lock()
        self.token_reservations = deque()
        self.ttl = max(30, number("MEM0_LEASE_SECONDS", 120))
        self.active = {}
        self.on_scan = None
        self.revision = 0
        self.next_reload = self.next_scan = 0
        self.pool = ThreadPoolExecutor(64, thread_name_prefix="profile")
        self.stop = Event()
        self.burst_until = 0

    def reserve(self, w, tokens=0):
        with self.guard, transaction() as c:
            now = time()
            p = self.p
            daily, init, _ = limits(p, now)
            if self.stop.is_set() or (w.rank >= 0 and not (init if w.init else daily)):
                raise DeferredCall()
            admission(c, self.tenant)
            c.execute(
                "SELECT 1 FROM spark_persona_core_schedule_lease WHERE execution_id=%s AND expires_at>%s",
                (w.run, now),
            )
            if not c.fetchone():
                raise DeferredCall()
            c.execute(
                """SELECT count(*),count(CASE WHEN started_at>%s THEN 1 END)
                FROM spark_persona_core_schedule_model_call WHERE tenant_id=%s AND started_at>%s""",
                (now - 60, self.tenant, now - 3600),
            )
            hourly, minute = c.fetchone()
            if minute >= p.model.minute_limit or (
                p.model.hourly_limit and hourly >= p.model.hourly_limit
            ):
                raise DeferredCall()
            while self.token_reservations and self.token_reservations[0][0] <= now - 60:
                self.token_reservations.popleft()
            # A single large request gets its own window to avoid permanent starvation.
            if (
                self.token_reservations
                and tokens + sum(n for _, n in self.token_reservations)
                > p.model.token_budget_per_minute
            ):
                raise DeferredCall()
            c.execute(
                "INSERT INTO spark_persona_core_schedule_model_call VALUES(%s,%s,%s)",
                (self.tenant, w.run, now),
            )
            c.execute(
                "UPDATE spark_persona_core_schedule_execution SET model_call_count=model_call_count+1 WHERE id=%s AND state='running'",
                (w.run,),
            )
            if not c.rowcount:
                raise DeferredCall()
            self.token_reservations.append((now, tokens))
        w.calls += 1

    def execute(self, w):
        with tracer().start_as_current_span(
            "profile.execute", record_exception=False, set_status_on_exception=False
        ) as span:
            span.set_attribute("persona.execution_id", w.run)
            issues = Issues()
            try:
                result = self._execute(w, issues)
            except DeferredCall:
                raise
            except Exception as exc:  # noqa: BLE001 - retain row failures alongside publication failure
                result = {"state": "error", "error": diagnostic(exc, "来源读取或发布")}
            return issues.result(result)

    def _execute(self, w, issues):
        user = next((k for k, v in ACCOUNTS.items() if v == w.uid), w.uid)
        if (
            w.data == "extended"
            and spark.enabled(self.tenant)
            and not (w.kind in ("spark", "bootstrap") and w.rank >= 2)
        ):
            staged = spark.stage(
                self.tenant,
                w.uid,
                initial=w.batch is not None or w.rank == 0,
                issues=issues,
            )
            if staged is False:
                return {"state": "failed", "error": "没有可发布的有效来源"}
        site = Site(user, w.data)
        with closing(site.db), closing(site.engine):
            resources = SimpleNamespace(
                llm=Meter(self, w),
                lease_id=w.run,
                limits=self.resources.limits,
                batches=self.resources.batches,
            )
            return site.sync(
                automatic=True, resources=resources, priority=0 if w.rank < 0 else 1
            )

    def finish(self, w, result, now):
        state = result["state"]
        delays = self.p.scheduler.retry_minutes
        failures = w.attempts
        retry = now + 3
        if state in ("error", "retry_wait", "failed"):
            failures += 1
            if failures > len(delays) or state == "failed":
                state = "failed"
            else:
                state = "retry_wait"
                retry = max(
                    now + delays[failures - 1] * 60, result.get("next_retry") or 0
                )
        elif state == "deferred":
            retry = now + 60
        with transaction() as c:
            admission(c, self.tenant)
            c.execute(
                "DELETE FROM spark_persona_core_schedule_lease WHERE execution_id=%s AND tenant_id=%s AND expires_at>%s",
                (w.run, self.tenant, now),
            )
            if not c.rowcount:
                return
            c.execute(
                """UPDATE spark_persona_core_schedule_execution SET finished_at=%s,state=%s,version=%s,error_message=%s,details=%s WHERE id=%s""",
                (
                    now,
                    state,
                    result.get("version"),
                    result.get("error"),
                    encode(
                        {
                            k: result[k]
                            for k in (
                                "changes",
                                "memories",
                                "fields",
                                "skipped",
                                "issues",
                            )
                            if k in result
                        }
                    ),
                    w.run,
                ),
            )
            if state in ("succeeded", "partial"):
                c.execute(
                    "DELETE FROM spark_persona_core_schedule_queue WHERE owner_id=%s AND state='running'",
                    (w.owner,),
                )
            else:
                c.execute(
                    "UPDATE spark_persona_core_schedule_queue SET state=%s,retry_at=%s,failure_count=%s WHERE owner_id=%s AND state='running'",
                    (
                        "failed" if state == "failed" else "queued",
                        retry,
                        failures,
                        w.owner,
                    ),
                )

    def collect(self):
        for key, (w, f) in list(self.active.items()):
            if not f.done():
                continue
            try:
                result = f.result()
            except DeferredCall:
                result = {"state": "deferred"}
            except Exception as exc:  # noqa: BLE001 - persist an isolated job failure
                result = {"state": "error", "error": diagnostic(exc)}
            with schedule_step(
                "保存用户同步结果并更新队列", uid=w.uid, dataset=w.data, run=w.run
            ):
                self.finish(w, result, time())
            if self.on_scan:
                log.log(
                    logging.WARNING if result.get("error") else logging.INFO,
                    "任务=%s uid=%s 状态=%s %s %s",
                    w.run,
                    w.uid,
                    result["state"],
                    result.get("error") or "",
                    " | ".join(result.get("issues", [])),
                )
            # Admission charges one unit, settle extra calls on completion.
            if w.lane in policy.LANES and w.calls > 1:
                self.credit[w.lane] -= 100 * (w.calls - 1)
            del self.active[key]

    def candidates(self, c, now, *, allowed_uids=None):
        daily, init, urgent = limits(self.p, now)
        soon = self.p.scheduler.compensation_at_percent / 100
        conditions = {
            "safety": "priority_level<0",
            "realtime": "priority_level BETWEEN 0 AND 2",
            "normal": "priority_level IN (3,4) AND %s < first_seen_at+(due_at-first_seen_at)*%s",
            "compensation": "priority_level IN (3,4) AND %s >= first_seen_at+(due_at-first_seen_at)*%s",
            "initialization": "priority_level>=5",
        }
        rows = {}
        for lane, condition in conditions.items():
            if lane == "initialization" and not init:
                continue
            if lane not in ("initialization", "safety") and not daily:
                continue
            if lane == "normal" and urgent:
                continue
            # Filter before LIMIT so a full window cannot hide an eligible retry.
            # Scheduled Spark work waits for the raw stage. Agent requests and
            # withdrawals retain their immediate, lease-protected read path.
            stage_filter = ""
            if spark.enabled(self.tenant):
                stage_filter = """AND (dataset<>'extended' OR priority_level<2
                  OR source_kind NOT IN ('spark','bootstrap') OR signal_key='raw-ready')"""
            quota_filter = ""
            quota_args = ()
            if allowed_uids is not None and lane != "safety":
                quota_filter = "AND user_id IN %s"
                quota_args = (allowed_uids,)
            args = (now, soon) if lane in ("normal", "compensation") else ()
            c.execute(
                f"""SELECT owner_id,user_id,dataset,priority_level,batch_id,first_seen_at,due_at,failure_count,source_kind
                FROM spark_persona_core_schedule_queue WHERE tenant_id=%s AND state='queued' AND ready_at<=%s AND retry_at<=%s AND {condition} {stage_filter} {quota_filter}
                AND NOT EXISTS (SELECT 1 FROM spark_persona_core_schedule_lease l
                    WHERE l.owner_id=spark_persona_core_schedule_queue.owner_id)
                ORDER BY due_at NULLS LAST,group_no,activity DESC,first_seen_at,owner_id LIMIT 64""",
                (self.tenant, now, now, *args, *quota_args),
            )
            rows[lane] = [Work(*r, lane) for r in c]
        return rows

    def claim(self, c, now):
        p = self.p
        dt = datetime.fromtimestamp(now, UTC)
        workers, concurrency, _ = p.worker_limits(dt)
        admission(c, self.tenant)
        c.execute(
            """SELECT e.priority_level FROM spark_persona_core_schedule_execution e JOIN spark_persona_core_schedule_lease l
            ON l.execution_id=e.id WHERE l.tenant_id=%s""",
            (self.tenant,),
        )
        used = sum(1 for row in c if row[0] is not None)
        # Under the tenant admission lock, count starts even after failure or restart.
        # Manual executions have NULL priority and withdrawals have negative priority.
        c.execute(
            """SELECT DISTINCT user_id FROM spark_persona_core_schedule_execution
            WHERE tenant_id=%s AND started_at>%s AND priority_level>=0""",
            (self.tenant, now - 600),
        )
        recent = {row[0] for row in c}
        limit = p.model.uid_limit_10m
        rows = self.candidates(
            c, now, allowed_uids=tuple(recent) if len(recent) >= limit else None
        )
        weights = p.scheduler.share_percent[
            "bootstrap" if rows.get("initialization") else "daily"
        ]
        if (
            concurrency
            and (
                self.burst_until > now
                or any(
                    w.rank == 0
                    and now - w.first >= p.model.p0_wait_trigger_minutes * 60
                    for w in rows.get("realtime", ())
                )
            )
            and rows.get("realtime")
            and p.model_plan.mode != "custom"
        ):
            concurrency = max(concurrency, p.model.peak_emergency_cap)
        # Logical workers share the executor. Count unfinished work across
        # time boundaries, without interrupting tasks when capacity shrinks.
        busy = Counter(w.worker_index for w, _ in self.active.values() if w.rank >= 0)
        available = [
            i
            for depth in range(concurrency)
            for i in range(workers)
            if busy[i] <= depth
        ]
        capacity = workers * concurrency
        process_limit = self.resources.limits.subjects if self.resources else 64
        if (
            p.active_mode == "launch"
            and self.resources
            and self.resources.default_subjects
        ):
            process_limit = p.model.max_concurrency
        claimed = []
        for _ in range(
            min(
                process_limit - len(self.active),
                p.model.max_concurrency - used,
            )
        ):
            allowed = [
                k
                for k, v in rows.items()
                if v and (k == "safety" or (available and used < capacity))
            ]
            if not allowed:
                break
            lane = choose_lane(allowed, weights, self.credit)
            w = rows[lane].pop(0)
            if w.owner in self.active:
                continue
            if w.rank >= 0 and w.uid not in recent and len(recent) >= limit:
                continue
            with schedule_step("领取用户任务并登记执行记录", uid=w.uid, dataset=w.data):
                c.execute(
                    "UPDATE spark_persona_core_schedule_queue SET state='running' WHERE owner_id=%s AND state='queued'",
                    (w.owner,),
                )
                if not c.rowcount:
                    continue
                mode = p.model_plan.mode
                c.execute(
                    """INSERT INTO spark_persona_core_schedule_execution(tenant_id,owner_id,user_id,dataset,batch_id,lane,priority_level,source_kind,mode,state,first_seen_at,due_at,started_at,attempt_count)
                  VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,'running',%s,%s,%s,%s) RETURNING id""",
                    (
                        self.tenant,
                        w.owner,
                        w.uid,
                        w.data,
                        w.batch,
                        lane,
                        w.rank,
                        w.kind,
                        mode,
                        w.first,
                        w.due,
                        now,
                        w.attempts + 1,
                    ),
                )
                w.run = c.fetchone()[0]
                c.execute(
                    "INSERT INTO spark_persona_core_schedule_lease VALUES(%s,%s,%s,%s)",
                    (w.run, self.tenant, w.owner, now + self.ttl),
                )
            if w.rank >= 0:
                w.worker_index = available.pop(0)
            used += 1
            if w.rank >= 0:
                recent.add(w.uid)
            claimed.append(w)
        return claimed

    def renew(self):
        ids = [w.run for w, _ in list(self.active.values())]
        if ids:
            with transaction() as c:
                now = time()
                c.execute(
                    "UPDATE spark_persona_core_schedule_lease SET expires_at=%s WHERE tenant_id=%s AND execution_id IN %s AND expires_at>%s",
                    (now + self.ttl, self.tenant, tuple(ids), now),
                )

    def reload_policy(self):
        if monotonic() >= self.next_reload:
            try:
                version, candidate = policy_store.read(self.tenant)
                if candidate.timezone != self.p.timezone:
                    raise ValueError("时区变化需要重启调度器")
                if self.p.stopped and not candidate.stopped:
                    self.next_scan = 0
                self.p = candidate
                self.revision = version
                policy_store.report(self.tenant, version, candidate)
            except Exception:
                log.exception("Invalid schedule, keeping previous policy")
                try:
                    policy_store.report(
                        self.tenant,
                        self.revision,
                        self.p,
                        "策略加载失败，继续使用上次配置",
                    )
                except Exception:
                    log.exception("Cannot report policy status")
            self.next_reload = monotonic() + self.p.scheduler.reload_seconds
            self.next_scan = min(
                self.next_scan, monotonic() + self.p.daily.scan_minutes * 60
            )

    def tick(self):
        if self.stop.is_set():
            return
        self.collect()
        self.reload_policy()
        with transaction() as c:
            with schedule_step("回收超时的执行记录"):
                recover(c, self.tenant, time())
            with schedule_step("检查权限变更与撤回请求"):
                backlog.safety(c, self.tenant, self.p, time())
            with schedule_step("检查用户检索记录并调整优先级"):
                if not self.p.stopped:
                    backlog.signals(c, self.tenant, self.p, time())
            with schedule_step("按优先级选择待执行任务"):
                work = (
                    self.claim(c, time())
                    if len(self.active) < self.p.model.max_concurrency
                    else []
                )
        for w in work:
            with schedule_step("启动用户同步", uid=w.uid, dataset=w.data, run=w.run):
                self.active[w.owner] = (w, self.pool.submit(self.execute, w))

    def maintenance(self):
        if self.p.stopped or self.stop.is_set() or monotonic() < self.next_scan:
            return
        policy_at_scan = self.p
        start_clock = monotonic()
        with transaction() as c:
            started = time()
            with schedule_step("扫描待同步的用户和来源变更"):
                backlog.scan(c, self.tenant, policy_at_scan, started)
            with schedule_step("保存本轮扫描结果"):
                details = backlog.record_scan(
                    c, self.tenant, started, policy_at_scan.daily.scan_minutes * 60
                )
            c.execute(
                "DELETE FROM spark_persona_core_schedule_model_call WHERE tenant_id=%s AND started_at<%s",
                (self.tenant, time() - 7200),
            )
        self.next_scan = start_clock + policy_at_scan.daily.scan_minutes * 60
        source_batches.run(
            self.tenant,
            policy_at_scan,
            lambda: self.stop.is_set() or self.p.stopped or self.p != policy_at_scan,
        )
        progress.info(
            "同步扫描完成 租户=%s %s", self.tenant, backlog.queue_message(details)
        )
        if self.on_scan:
            self.on_scan(self)

    def report(self, kind):
        with transaction() as c:
            now = time()
            recovered = 0
            if kind == "checkpoint" and not self.p.stopped:
                with schedule_step("核对未确认的变更并补入队列"):
                    recovered = backlog.reconcile(c, self.tenant, self.p, now)
            summary = backlog.queue_summary(c, self.tenant, now)
            if kind == "checkpoint":
                summary["recovered"] = recovered
            c.execute(
                "SELECT count(*) FROM spark_persona_core_schedule_queue WHERE tenant_id=%s AND priority_level=0 AND due_at<=%s AND state='queued'",
                (self.tenant, now + 900),
            )
            urgent = c.fetchone()[0]
            c.execute(
                "SELECT avg(finished_at-started_at) FROM spark_persona_core_schedule_execution WHERE tenant_id=%s AND state='succeeded' AND priority_level=0 AND finished_at>%s",
                (self.tenant, now - 86400),
            )
            elapsed = c.fetchone()[0]
            summary["p0_due_15m"] = urgent
            if urgent and elapsed:
                # Measured subject service time and open slots. This is an optimistic upper estimate.
                slots = sum(limits(self.p, now + i * 60)[0] for i in range(15))
                capacity = int(60 * slots / max(0.01, elapsed))
                summary["p0_estimated_capacity"] = capacity
                if urgent > capacity:
                    self.burst_until = now + 60
                    log.warning(
                        "P0 capacity risk: %s waiting, estimated %s slots",
                        urgent,
                        capacity,
                    )
            for m in self.p.scheduler.forecast_minutes:
                c.execute(
                    "SELECT count(*) FROM spark_persona_core_schedule_queue WHERE tenant_id=%s AND due_at<=%s",
                    (self.tenant, now + m * 60),
                )
                summary[f"due_{m}m"] = c.fetchone()[0]
            c.execute(
                "SELECT count(*) FROM spark_persona_core_schedule_model_call WHERE tenant_id=%s AND started_at>%s",
                (self.tenant, now - 3600),
            )
            summary["calls_last_hour"] = c.fetchone()[0]
            c.execute(
                """SELECT count(DISTINCT user_id), count(CASE WHEN started_at>%s THEN 1 END)
                FROM spark_persona_core_schedule_execution
                WHERE tenant_id=%s AND started_at>%s AND priority_level>=0""",
                (now - 60, self.tenant, now - 600),
            )
            summary["uids_last_10m"], summary["dispatched_last_minute"] = c.fetchone()
            summary["uid_limit_10m"] = self.p.model.uid_limit_10m
            c.execute(
                """INSERT INTO spark_persona_core_schedule_execution(tenant_id,source_kind,state,started_at,finished_at,details)
            VALUES(%s,%s,'succeeded',%s,%s,%s)""",
                (self.tenant, kind, now, time(), encode(summary)),
            )
        progress.log(
            logging.WARNING if summary["overdue"] else logging.INFO,
            "同步进度 租户=%s %s 近1分钟常规派发=%s 近10分钟UID已用=%s/%s 剩余UID额度=%s 近1小时模型调用=%s",
            self.tenant,
            backlog.queue_message(summary),
            summary["dispatched_last_minute"],
            summary["uids_last_10m"],
            summary["uid_limit_10m"],
            max(0, summary["uid_limit_10m"] - summary["uids_last_10m"]),
            summary["calls_last_hour"],
        )


def serve(role="all", *, on_scan=None):
    configure()
    if os.getenv("MEM0_SERVER_URL") and not os.getenv("MEM0_SERVER_KEY"):
        raise ValueError("远程接口需要 MEM0_SERVER_KEY")
    tenant = os.getenv("MEM0_TENANT", "demo")
    with closing(connect()) as db, Resources() as resources:
        db.autocommit = True
        if role != "worker":
            with db.cursor() as c:
                while True:
                    c.execute(
                        "SELECT pg_try_advisory_lock(2014,hashtext(%s))", (tenant,)
                    )
                    if c.fetchone()[0]:
                        break
                    if marker := os.getenv("PERSONA_CHILD_READY"):
                        from pathlib import Path

                        Path(marker).touch()
                    if role == "all":
                        raise SystemExit(
                            f"租户={tenant} 已有其他实例持有调度锁，本次启动已退出。"
                            "请用 bash start_worker.sh --status 检查，或查看后端容器日志。"
                        )
                    sleep(3)
        with transaction() as c:
            if role == "all":
                backlog.install(c)
            if role != "worker":
                backlog.enqueue_config_changes(c, tenant)
            version, p = policy_store.read(tenant)
            recover(c, tenant, time())
        d = Dispatcher(tenant, p, resources)
        d.revision = version
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: d.stop.set())
        sched = BackgroundScheduler(
            timezone=p.timezone,
            job_defaults={
                "coalesce": True,
                "max_instances": 1,
                "misfire_grace_time": 60,
            },
        )
        if role != "worker":
            d.report("checkpoint")
        print(
            encode({"state": "started", "scheduler": "apscheduler", "tenant": tenant}),
            flush=True,
        )

        def failed(event):
            step = getattr(event.exception, "schedule_step", None) or {
                "dispatch": "分配用户同步任务",
                "scan": "扫描来源变更与维护队列",
                "checkpoint": "核对变更与统计队列",
                "forecast": "统计队列与估算紧急任务处理量",
            }.get(event.job_id, event.job_id)
            message = diagnostic(event.exception, step)
            log.error("%s", message)
            with transaction() as c:
                c.execute(
                    """INSERT INTO spark_persona_core_schedule_execution(tenant_id,source_kind,state,started_at,finished_at,error_message)
                  VALUES(%s,%s,'failed',%s,%s,%s)""",
                    (
                        tenant,
                        event.job_id,
                        event.scheduled_run_time.timestamp(),
                        time(),
                        message,
                    ),
                )

        sched.add_listener(failed, EVENT_JOB_ERROR)
        if role != "scheduler":
            sched.add_job(d.tick, "interval", seconds=1, id="dispatch")
        if role == "scheduler":
            sched.add_job(d.reload_policy, "interval", seconds=1, id="policy")
        if role != "worker":
            sched.add_job(
                d.maintenance,
                "interval",
                seconds=10,
                id="scan",
                next_run_time=datetime.now(UTC),
            )
            sched.add_job(
                d.report, "interval", minutes=1, args=["forecast"], id="forecast"
            )
            sched.add_job(
                d.report,
                "cron",
                hour="0,5,7",
                minute=0,
                args=["checkpoint"],
                id="checkpoint",
            )
        sched.start()
        d.on_scan = on_scan
        if on_scan:
            on_scan(d)
        if marker := os.getenv("PERSONA_CHILD_READY"):
            from pathlib import Path

            Path(marker).touch()
        try:
            while not d.stop.wait(3):
                d.renew()
                with db.cursor() as c:
                    c.execute("SELECT 1")
        finally:
            d.stop.set()
            sched.shutdown(wait=True)
            while any(not f.done() for _, f in d.active.values()):
                d.renew()
                sleep(1)
            d.pool.shutdown(wait=True)
            d.collect()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("apscheduler.executors").setLevel(logging.WARNING)
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=("all", "scheduler", "worker"), default="all")
    serve(parser.parse_args().role)
