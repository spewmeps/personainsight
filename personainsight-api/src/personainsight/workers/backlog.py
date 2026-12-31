"""Durable, tenant-scoped profile scheduling. Site publication remains authoritative."""

import json
import os
from datetime import datetime
from time import time

from personainsight.core.config import TZ, digest
from personainsight.migrations import ddl
from personainsight.models.registry import CONFIG_VERSION
from personainsight.repositories.database import transaction
from personainsight.repositories.db_driver import execute_values, sqlstate
from personainsight.repositories.spark import FEED, PROFILE
from personainsight.workers import spark
from personainsight.workers.diagnostics import schedule_step

SOURCE_EPOCH = """CASE
    WHEN trim(update_time::text) ~ '^[0-9]{10}$' THEN trim(update_time::text)::double precision
    WHEN trim(update_time::text) ~ '^[0-9]{13}$' THEN trim(update_time::text)::double precision / 1000.0
    ELSE extract(epoch from coalesce(update_time::timestamptz,current_timestamp))
END"""

LOGIN_EPOCH = """CASE
    WHEN trim(last_login_time::text) ~ '^[0-9]{10}$' THEN last_login_time::double precision
    WHEN trim(last_login_time::text) ~ '^[0-9]{13}$' THEN last_login_time::double precision / 1000.0
    WHEN trim(last_login_time::text) ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}'
        THEN coalesce(extract(epoch from last_login_time::text::timestamptz), 0)
    ELSE 0
END"""


def install(cur):
    cur.execute(ddl("05_profile.sql"))
    cur.execute(ddl("06_schedule.sql"))


def signal(site):
    # Only called by the authenticated, self-only Agent. No console request headers.
    site.execute(
        """INSERT INTO spark_persona_core_profile_user_activity(owner_id,accessed_at) VALUES(%s,%s)
      ON DUPLICATE KEY UPDATE accessed_at=greatest(spark_persona_core_profile_user_activity.accessed_at,excluded.accessed_at)""",
        (site.owner, time()),
    )


def prefix(tenant, data):
    return digest([tenant, data, None]) + ":"


def source_query(cur, sql, params):
    # Preserve the fast native cast for clean sources. A malformed varchar
    # must not abort the entire timer transaction before per-row validation.
    cur.execute("SAVEPOINT spark_dates")
    try:
        cur.execute(sql, params)
        rows = cur.fetchall() if cur.description else None
    except Exception as exc:
        if sqlstate(exc) not in ("22007", "22008", "22009", "22P02", "0A000"):
            raise
        cur.execute("ROLLBACK TO SAVEPOINT spark_dates")
        cur.execute("""CREATE OR REPLACE FUNCTION pg_temp.persona_source_time(raw_value text)
        RETURNS timestamptz LANGUAGE plpgsql AS $$
        BEGIN
            RETURN raw_value::timestamptz;
        EXCEPTION WHEN data_exception OR feature_not_supported THEN
            RETURN NULL;
        END; $$""")
        cur.execute(
            sql.replace(
                "update_time::timestamptz",
                "pg_temp.persona_source_time(update_time::text)",
            ).replace(
                "last_login_time::text::timestamptz",
                "pg_temp.persona_source_time(last_login_time::text)",
            ),
            params,
        )
        rows = cur.fetchall() if cur.description else None
    cur.execute("RELEASE SAVEPOINT spark_dates")
    return rows


def seed(cur, tenant, p, now):
    cfg = p.initialization
    if not cfg.enabled or not spark.enabled(tenant):
        return
    cur.execute(
        "SELECT started_at FROM spark_persona_core_schedule_batch WHERE tenant_id=%s AND batch_id=%s",
        (tenant, cfg.batch_id),
    )
    if cur.fetchone():
        return
    cutoff = now - cfg.lookback_days * 86400
    # A single snapshot fixes membership.
    source_query(
        cur,
        f"""INSERT INTO spark_persona_core_schedule_queue(owner_id,tenant_id,user_id,dataset,priority_level,source_kind,batch_id,
          group_no,first_seen_at,last_seen_at,due_at,ready_at,activity)
        SELECT x.owner_id,%s,x.uid::text,'extended',CASE WHEN x.recent>=%s THEN 5 ELSE 6 END,'bootstrap',%s,
          CASE WHEN x.agent>=%s THEN 0 WHEN x.viewed>=%s THEN 1 ELSE 2 END,%s,%s,
          CASE WHEN x.recent>=%s THEN %s ELSE %s END,%s,x.recent
        FROM (SELECT p.uid,%s||p.uid::text AS owner_id,a.accessed_at agent,f.viewed,
          greatest(coalesce(a.accessed_at,0),coalesce(f.viewed,0),{LOGIN_EPOCH}) recent
          FROM {PROFILE} p LEFT JOIN (
            SELECT uid,max({SOURCE_EPOCH}) viewed FROM {FEED}
            WHERE type=1 AND coalesce(del_flag,0)=0 GROUP BY uid
          ) f ON f.uid=p.uid LEFT JOIN spark_persona_core_profile_user_activity a ON a.owner_id=%s||p.uid::text
          WHERE coalesce(p.del_flag,0)=0) x
        WHERE (x.recent>=%s OR %s) AND NOT EXISTS(
          SELECT 1 FROM spark_persona_core_sync_user_state s WHERE s.owner_id=x.owner_id AND s.key='published' AND s.value<>'null')
        ON DUPLICATE KEY UPDATE NOTHING""",
        (
            tenant,
            cutoff,
            cfg.batch_id,
            cutoff,
            cutoff,
            now,
            now,
            cutoff,
            now + p.scheduler.deadlines_minutes["P5"] * 60,
            now + (p.scheduler.deadlines_minutes["P6"] or 0) * 60
            if p.scheduler.deadlines_minutes["P6"]
            else None,
            now,
            prefix(tenant, "extended"),
            prefix(tenant, "extended"),
            cutoff,
            cfg.include_other_employees,
        ),
    )
    cur.execute(
        "INSERT INTO spark_persona_core_schedule_batch VALUES(%s,%s,%s,%s)",
        (tenant, cfg.batch_id, now, cur.rowcount),
    )


def feed_window(counts):
    """Return the shortest applicable merge window for outstanding Spark changes."""
    if any(counts.get(i, 0) for i in (0, 7, 8, 9, 10, 11)):
        return 15
    if any(counts.get(i, 0) >= n for i, n in ((2, 3), (3, 3), (5, 1), (6, 3))):
        return 120
    if counts.get(1, 0) >= 10 or counts.get(4, 0) >= 5:
        return 360
    return 1440


def enqueue(cur, tenant, p, rows, now, *, windows=None):
    values = []
    for key, data, rank, kind, first, last, token in rows:
        with schedule_step(
            "计算用户任务的执行时间和截止时间", uid=key.partition(":")[2], dataset=data
        ):
            first, last = min(first, now), min(last, now)
            due = first + p.scheduler.deadlines_minutes[f"P{max(0, rank)}"] * 60
            ready = (
                min(last + p.merge, first + p.daily.max_merge_minutes * 60, due - 60)
                if rank == 4
                else now
            )
            if windows and key in windows and rank >= 3:
                # Anchor to the first change. A busy user cannot postpone a batch indefinitely.
                window = windows[key]
                if window == 120:
                    window = min(120, p.merge // 60)
                due = max(due, first + window * 60)
                ready = first + window * 60
            values.append(
                (
                    key,
                    tenant,
                    key.split(":")[1],
                    data,
                    rank,
                    kind,
                    first,
                    last,
                    due,
                    ready,
                    token,
                )
            )
    if not values:
        return
    # Each caller supplies one dataset. A bulk write cannot identify a bad row.
    with schedule_step(
        f"写入同步队列（本批 {len(values)} 项）",
        uid=values[0][2] if len(values) == 1 else None,
        dataset=values[0][3],
    ):
        _write_queue(cur, p, values)


def _write_queue(cur, p, values):
    execute_values(
        cur,
        """INSERT INTO spark_persona_core_schedule_queue(owner_id,tenant_id,user_id,dataset,priority_level,source_kind,
       first_seen_at,last_seen_at,due_at,ready_at,signal_key) VALUES %s
       ON DUPLICATE KEY UPDATE
       retry_at=CASE WHEN excluded.priority_level<spark_persona_core_schedule_queue.priority_level THEN 0 ELSE spark_persona_core_schedule_queue.retry_at END,
       source_kind=CASE WHEN excluded.priority_level<spark_persona_core_schedule_queue.priority_level THEN excluded.source_kind ELSE spark_persona_core_schedule_queue.source_kind END,
       ready_at=CASE WHEN excluded.source_kind<>'spark' AND spark_persona_core_schedule_queue.priority_level=4 AND excluded.priority_level=4
          THEN least(greatest(spark_persona_core_schedule_queue.ready_at,excluded.ready_at),spark_persona_core_schedule_queue.first_seen_at+"""
        + str(p.daily.max_merge_minutes * 60)
        + """,spark_persona_core_schedule_queue.due_at-60)
          ELSE least(spark_persona_core_schedule_queue.ready_at,excluded.ready_at) END,
       priority_level=least(spark_persona_core_schedule_queue.priority_level,excluded.priority_level),
       first_seen_at=least(spark_persona_core_schedule_queue.first_seen_at,excluded.first_seen_at),
       last_seen_at=greatest(spark_persona_core_schedule_queue.last_seen_at,excluded.last_seen_at),
       due_at=least(spark_persona_core_schedule_queue.due_at,excluded.due_at),
       state=CASE WHEN spark_persona_core_schedule_queue.state='failed' AND excluded.last_seen_at>spark_persona_core_schedule_queue.last_seen_at THEN 'queued' ELSE spark_persona_core_schedule_queue.state END,
       failure_count=CASE WHEN excluded.last_seen_at>spark_persona_core_schedule_queue.last_seen_at THEN 0 ELSE spark_persona_core_schedule_queue.failure_count END,
       signal_key=CASE WHEN spark_persona_core_schedule_queue.signal_key='raw-ready'
          AND (excluded.source_kind<>'spark' OR excluded.last_seen_at<=spark_persona_core_schedule_queue.last_seen_at)
          THEN 'raw-ready' ELSE excluded.signal_key END""",
        values,
        page_size=500,
    )


def signals(cur, tenant, p, now):
    if not p.daily.agent_boost:
        return
    for data in ("baseline", "extended"):
        pre = prefix(tenant, data)
        dirty = "false"
        if data == "extended" and spark.enabled(tenant):
            dirty = " OR ".join(
                f"EXISTS(SELECT 1 FROM {table} WHERE uid=split_part(a.owner_id,':',2)::bigint AND coalesce(is_flash,0)=0)"
                for table in [PROFILE, FEED]
            )
        cur.execute(
            f"""SELECT a.owner_id,a.accessed_at,s.value IS NOT NULL AND s.value<>'null', q.owner_id IS NOT NULL OR d.owner_id IS NOT NULL OR {dirty}
          FROM spark_persona_core_profile_user_activity a LEFT JOIN spark_persona_core_sync_user_state s ON s.owner_id=a.owner_id AND s.key='published'
          LEFT JOIN spark_persona_core_sync_pending_user d ON d.owner_id=a.owner_id LEFT JOIN spark_persona_core_schedule_queue q ON q.owner_id=a.owner_id
          WHERE a.owner_id LIKE %s AND a.accessed_at>a.consumed_at ORDER BY a.accessed_at LIMIT 500""",
            (pre + "%",),
        )
        rows = cur.fetchall()
        work = []
        for key, stamp, pub, changed in rows:
            missing = not pub
            if missing or changed:
                work.append(
                    (key, data, 0 if missing else 1, "agent", stamp, stamp, str(stamp))
                )
        enqueue(cur, tenant, p, work, now)
        if rows:
            execute_values(
                cur,
                """UPDATE spark_persona_core_profile_user_activity SET consumed_at=v.ts::double precision
            FROM (VALUES %s) AS v(k,ts) WHERE owner_id=v.k""",
                [(r[0], r[1]) for r in rows],
            )


def reconcile(cur, tenant, p, now):
    # Rebuild a lost local outbox entry from unconfirmed change records.
    recovered = 0
    for data in ("baseline", "extended"):
        cur.execute(
            """SELECT l.owner_id,min(extract(epoch from l.created_at)),max(extract(epoch from l.created_at)),
            min(CASE WHEN l.operation='DELETE' THEN -1 ELSE 3 END)
            FROM spark_persona_core_source_change_log l LEFT JOIN spark_persona_core_schedule_queue q ON q.owner_id=l.owner_id
            WHERE l.owner_id LIKE %s AND l.confirmed_at IS NULL AND q.owner_id IS NULL
            GROUP BY l.owner_id""",
            (prefix(tenant, data) + "%",),
        )
        rows = [(k, data, n, "reconcile", f, t, str(t)) for k, f, t, n in cur]
        enqueue(cur, tenant, p, rows, now)
        recovered += len(rows)
    return recovered


def safety(cur, tenant, p, now):
    for data in ("baseline", "extended"):
        cur.execute(
            """SELECT d.owner_id,extract(epoch from d.changed_at AT TIME ZONE 'UTC')
          FROM spark_persona_core_sync_pending_user d LEFT JOIN spark_persona_core_schedule_queue q ON q.owner_id=d.owner_id
          WHERE d.owner_id LIKE %s AND d.priority=0 AND (q.owner_id IS NULL OR q.priority_level>=0)
          LIMIT 500""",
            (prefix(tenant, data) + "%",),
        )
        enqueue(
            cur, tenant, p, [(k, data, -1, "safety", t, t, str(t)) for k, t in cur], now
        )


def enqueue_config_changes(cur, tenant):
    # Deployment check runs once at scheduler startup, outside the polling loop.
    cur.execute(
        """INSERT INTO spark_persona_core_sync_pending_user(owner_id,changed_at,priority)
        SELECT owner_id,current_timestamp AT TIME ZONE 'UTC',2 FROM spark_persona_core_sync_user_state
        WHERE key='published' AND value<>'null'
        AND (owner_id LIKE %s OR owner_id LIKE %s)
        AND coalesce(value::json->>'config','')<>%s
        ON DUPLICATE KEY UPDATE NOTHING""",
        (
            prefix(tenant, "baseline") + "%",
            prefix(tenant, "extended") + "%",
            CONFIG_VERSION,
        ),
    )


def enqueue_due(cur, tenant):
    if os.getenv("DEMO_AS_OF"):
        return
    cur.execute(
        """INSERT INTO spark_persona_core_sync_pending_user(owner_id,changed_at,priority)
        SELECT DISTINCT m.owner_id,current_timestamp AT TIME ZONE 'UTC',2
        FROM spark_persona_core_profile_compute_state m
        WHERE m.next_compute_at<=current_timestamp AND m.owner_id LIKE %s
        AND EXISTS (SELECT 1 FROM spark_persona_core_sync_user_state s WHERE s.owner_id=m.owner_id AND s.key='spark_keys')
        AND NOT EXISTS (SELECT 1 FROM spark_persona_core_sync_user_state s WHERE s.owner_id=m.owner_id AND s.key='clock' AND s.value<>'null')
        ON DUPLICATE KEY UPDATE NOTHING""",
        (prefix(tenant, "extended") + "%",),
    )


def scan(cur, tenant, p, now):
    enqueue_due(cur, tenant)
    seed(cur, tenant, p, now)
    recent = (
        now - p.daily.recent_agent_hours * 3600 if p.daily.agent_boost else float("inf")
    )
    for data in ("baseline", "extended"):
        pre = prefix(tenant, data)
        cur.execute(
            """SELECT d.owner_id,d.priority,extract(epoch from d.changed_at AT TIME ZONE 'UTC'),a.accessed_at,
             (SELECT min(extract(epoch from l.created_at)) FROM spark_persona_core_source_change_log l WHERE l.owner_id=d.owner_id AND l.confirmed_at IS NULL)
          FROM spark_persona_core_sync_pending_user d LEFT JOIN spark_persona_core_profile_user_activity a ON a.owner_id=d.owner_id
          WHERE d.owner_id LIKE %s AND NOT EXISTS(SELECT 1 FROM spark_persona_core_schedule_queue q WHERE q.owner_id=d.owner_id AND d.priority<>0 AND
            ((q.batch_id IS NOT NULL AND q.priority_level>=5) OR (q.source_kind='spark' AND q.state='queued')))""",
            (pre + "%",),
        )
        enqueue(
            cur,
            tenant,
            p,
            [
                (
                    k,
                    data,
                    -1 if n == 0 else 2 if (a or 0) >= recent else 3,
                    "local",
                    first or t,
                    t,
                    str(t),
                )
                for k, n, t, a, first in cur
            ],
            now,
        )
    if not spark.enabled(tenant):
        return
    pre = prefix(tenant, "extended")
    cur.execute(
        "SELECT min(started_at) FROM spark_persona_core_schedule_batch WHERE tenant_id=%s",
        (tenant,),
    )
    launched = cur.fetchone()[0] or 0
    sources = source_query(
        cur,
        f"""SELECT f.uid,min(f.rank_no),min(f.stamp),max(f.stamp),max(a.accessed_at),f.kind,count(distinct f.entity)
        FROM (
          SELECT uid,CASE WHEN del_flag=1 THEN -1 ELSE 3 END rank_no,{SOURCE_EPOCH} stamp,0 kind,uid::text entity
          FROM {PROFILE} WHERE is_flash=0 OR is_flash IS NULL
          UNION ALL SELECT uid,CASE WHEN del_flag=1 THEN -1 WHEN type IN (1,4) THEN 4 ELSE 3 END,
          {SOURCE_EPOCH},type,coalesce(nullif(uni_entity_id,''),id::text) FROM {FEED} WHERE is_flash=0 OR is_flash IS NULL
        ) f LEFT JOIN spark_persona_core_profile_user_activity a ON a.owner_id=%s||f.uid::text
        LEFT JOIN spark_persona_core_sync_user_state s ON s.owner_id=%s||f.uid::text AND s.key='instance'
        LEFT JOIN spark_persona_core_schedule_queue q ON q.owner_id=s.owner_id
        WHERE f.rank_no=-1 OR f.stamp>=%s OR (s.owner_id IS NOT NULL AND (q.batch_id IS NULL OR q.priority_level<5))
        GROUP BY f.uid,f.kind""",
        (pre, pre, launched),
    )
    pending = {}
    for uid, rank, first, last, accessed, kind, count in sources:
        current = pending.setdefault(uid, [rank, first, last, accessed, {}])
        current[0] = min(current[0], rank)
        current[1] = min(current[1], first)
        current[2] = max(current[2], last)
        current[4][kind] = count
    work = []
    windows = {}
    for uid, (rank, first, last, accessed, counts) in pending.items():
        if (accessed or 0) >= recent:
            rank = min(rank, 2)
        key = pre + str(uid)
        windows[key] = feed_window(counts)
        work.append((key, "extended", rank, "spark", first, last, str(last)))
    enqueue(cur, tenant, p, work, now, windows=windows)


def queue_summary(cur, tenant, now):
    """Count tasks by state. Readiness here only considers the two time gates."""
    cur.execute(
        """SELECT count(*), count(CASE WHEN due_at<%s THEN 1 END), min(first_seen_at),
          count(CASE WHEN state='queued' AND ready_at<=%s AND retry_at<=%s THEN 1 END),
          count(CASE WHEN state='queued' THEN 1 END),
          count(CASE WHEN state='running' THEN 1 END),
          count(CASE WHEN state='failed' THEN 1 END)
          FROM spark_persona_core_schedule_queue WHERE tenant_id=%s""",
        (now, now, now, tenant),
    )
    total, late, oldest, ready, queued, running, failed = cur.fetchone()
    return {
        "pending": total,
        "overdue": late,
        "oldest": oldest,
        "queued": queued,
        "ready": ready,
        "waiting": queued - ready,
        "running": running,
        "failed": failed,
    }


def queue_message(summary):
    return (
        "队列总数={pending} 待同步={queued}（已到执行时间={ready} 等待合并或重试={waiting}）"
        " 运行中={running} 已失败={failed} 逾期={overdue}"
    ).format(**summary)


def record_scan(cur, tenant, started, interval, *, source_pending=None):
    """Persist the scan itself, including empty scans, without creating a user job."""
    now = time()
    if source_pending is None:
        details = queue_summary(cur, tenant, now)
    else:
        details = {"source_pending": source_pending}
    details["interval_seconds"] = interval
    cur.execute(
        """INSERT INTO spark_persona_core_schedule_execution
        (tenant_id,source_kind,state,started_at,finished_at,details)
        VALUES(%s,'scan','succeeded',%s,%s,%s)""",
        (tenant, started, time(), json.dumps(details)),
    )
    return details


def latest_scan(cur, tenant):
    cur.execute(
        """SELECT state,finished_at,details,error_message FROM spark_persona_core_schedule_execution
       WHERE tenant_id=%s AND user_id IS NULL AND source_kind='scan'
       ORDER BY id DESC LIMIT 1""",
        (tenant,),
    )
    row = cur.fetchone()
    if not row:
        return None
    state, finished, raw, error = row
    details = json.loads(raw or "{}")
    interval = details.get("interval_seconds")
    return {
        "state": state,
        "finished": finished,
        "details": details,
        "error": error,
        "stale": bool(interval and finished and time() > finished + interval + 60),
    }


def history(
    tenant,
    uid=None,
    state=None,
    before=None,
    limit=50,
    batch=None,
    kind=None,
    day=None,
    since=None,
    source_kind=None,
):
    where = ["tenant_id=%s"]
    args = [tenant]
    if kind:
        where.append("user_id IS NULL" if kind == "timer" else "user_id IS NOT NULL")
    if day or since:
        start = datetime.combine(day or since, datetime.min.time(), TZ)
        where.append("started_at>=%s")
        args.append(start.timestamp())
        if day:
            where.append("started_at<%s")
            args.append(start.timestamp() + 86400)
    for condition, value in [
        ("user_id=%s", uid),
        ("source_kind=%s", source_kind),
        ("state=%s", state),
        ("id<%s", before),
        ("batch_id=%s", batch),
    ]:
        if value is not None:
            where.append(condition)
            args.append(value)
    with transaction() as c:
        c.execute(
            "SELECT id,user_id AS uid,dataset,batch_id AS batch,lane,priority_level AS level_no,source_kind,mode,state,first_seen_at AS first_seen,due_at AS due,started_at AS started,finished_at AS finished,version,attempt_count AS attempt,model_call_count AS calls,error_message AS error,details FROM spark_persona_core_schedule_execution WHERE "
            + " AND ".join(where)
            + " ORDER BY id DESC LIMIT %s",
            (*args, limit + 1),
        )
        cols = [x.name for x in c.description]
        items = [dict(zip(cols, r)) for r in c]
        scan = latest_scan(c, tenant)
        for item in items:
            item["details"] = json.loads(item["details"] or "{}")
            item["duration_ms"] = (
                round((item["finished"] - item["started"]) * 1000)
                if item["finished"]
                else None
            )
            item["overdue"] = bool(
                item["due"] and (item["finished"] or time()) > item["due"]
            )
        c.execute(
            """SELECT state,priority_level,count(*),min(first_seen_at),sum(CASE WHEN due_at<%s THEN 1 ELSE 0 END)
          FROM spark_persona_core_schedule_queue WHERE tenant_id=%s"""
            + (" AND user_id=%s" if uid else "")
            + " GROUP BY state,priority_level",
            (time(), tenant, uid) if uid else (time(), tenant),
        )
        queue = [
            dict(zip(("state", "level", "count", "oldest", "overdue"), r)) for r in c
        ]
        c.execute(
            """SELECT b.batch_id,b.started_at,b.total,count(q.owner_id) AS remaining,
            sum(CASE WHEN q.state='failed' THEN 1 ELSE 0 END) AS failure_count
            FROM spark_persona_core_schedule_batch b LEFT JOIN spark_persona_core_schedule_queue q ON b.tenant_id=q.tenant_id AND b.batch_id=q.batch_id
            WHERE b.tenant_id=%s GROUP BY b.batch_id,b.started_at,b.total ORDER BY b.started_at DESC LIMIT 20""",
            (tenant,),
        )
        batches = [
            dict(zip(("batch", "started", "total", "remaining", "failed"), r))
            for r in c
        ]
    return {
        "latest_scan": scan,
        "items": items[:limit],
        "next_before": items[limit - 1]["id"] if len(items) > limit else None,
        "queue": queue,
        "batches": batches,
    }


def active_users(tenant):
    """Only live leases, independent of pagination and historical time filters."""
    with transaction() as cur:
        cur.execute(
            """SELECT e.id,e.user_id,e.dataset,e.source_kind,e.started_at
            FROM spark_persona_core_schedule_lease l
            JOIN spark_persona_core_schedule_execution e ON e.id=l.execution_id
            WHERE l.tenant_id=%s AND e.tenant_id=l.tenant_id AND e.state='running'
            AND l.expires_at>extract(epoch FROM clock_timestamp())
            ORDER BY e.started_at,e.id""",
            (tenant,),
        )
        return [
            dict(zip(("id", "uid", "dataset", "source_kind", "started"), row))
            for row in cur
        ]
