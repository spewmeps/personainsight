"""Durable, tenant-scoped profile scheduling. Site publication remains authoritative."""

import json
import os
from datetime import datetime
from time import time

from psycopg2.extras import execute_values

from personainsight.core.config import TZ, digest
from personainsight.migrations import ddl
from personainsight.models.registry import CONFIG_VERSION
from personainsight.repositories.database import transaction
from personainsight.repositories.spark import FEED, PROFILE
from personainsight.workers import spark


def install(cur):
    cur.execute(ddl("leases.sql"))
    cur.execute(ddl("memory_compute_state.sql"))
    cur.execute(ddl("profile_schedule.sql"))


def signal(site):
    # Only called by the authenticated, self-only Agent. No console request headers.
    site.execute(
        """INSERT INTO spark_profile_activity(owner_id,accessed) VALUES(%s,%s)
      ON DUPLICATE KEY UPDATE accessed=greatest(spark_profile_activity.accessed,excluded.accessed)""",
        (site.owner, time()),
    )


def prefix(tenant, data):
    return digest([tenant, data, None]) + ":"


def seed(cur, tenant, p, now):
    cfg = p.initialization
    if not cfg.enabled or not spark.enabled(tenant):
        return
    cur.execute(
        "SELECT started FROM spark_profile_batch WHERE tenant=%s AND batch=%s",
        (tenant, cfg.batch_id),
    )
    if cur.fetchone():
        return
    cutoff = now - cfg.lookback_days * 86400
    # A single snapshot fixes membership. Login timestamps may be seconds or milliseconds.
    cur.execute(
        f"""INSERT INTO spark_profile_queue(owner_id,tenant,uid,dataset,level_no,source_kind,batch,
          group_no,first_seen,last_seen,due,ready,activity)
        SELECT x.owner_id,%s,x.uid::text,'extended',CASE WHEN x.recent>=%s THEN 5 ELSE 6 END,'bootstrap',%s,
          CASE WHEN x.agent>=%s THEN 0 WHEN x.viewed>=%s THEN 1 ELSE 2 END,%s,%s,
          CASE WHEN x.recent>=%s THEN %s ELSE %s END,%s,x.recent
        FROM (SELECT p.uid,%s||p.uid::text AS owner_id,a.accessed agent,f.viewed,
          greatest(coalesce(a.accessed,0),coalesce(f.viewed,0),
           CASE WHEN p.last_login_time>100000000000 THEN p.last_login_time/1000 ELSE coalesce(p.last_login_time,0) END) recent
          FROM {PROFILE} p LEFT JOIN (
            SELECT uid,max(extract(epoch from update_time::timestamptz)) viewed FROM {FEED}
            WHERE type=1 AND coalesce(del_flag,0)=0 GROUP BY uid
          ) f ON f.uid=p.uid LEFT JOIN spark_profile_activity a ON a.owner_id=%s||p.uid::text
          WHERE coalesce(p.del_flag,0)=0) x
        WHERE (x.recent>=%s OR %s) AND NOT EXISTS(
          SELECT 1 FROM spark_site_settings s WHERE s.owner_id=x.owner_id AND s.key='published' AND s.value<>'null')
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
        "INSERT INTO spark_profile_batch VALUES(%s,%s,%s,%s)",
        (tenant, cfg.batch_id, now, cur.rowcount),
    )


def enqueue(cur, tenant, p, rows, now):
    values = []
    for key, data, rank, kind, first, last, token in rows:
        first, last = min(first, now), min(last, now)
        due = first + p.scheduler.deadlines_minutes[f"P{max(0, rank)}"] * 60
        ready = (
            min(last + p.merge, first + p.daily.max_merge_minutes * 60, due - 60)
            if rank == 4
            else now
        )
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
    execute_values(
        cur,
        """INSERT INTO spark_profile_queue(owner_id,tenant,uid,dataset,level_no,source_kind,
       first_seen,last_seen,due,ready,signal_key) VALUES %s
       ON DUPLICATE KEY UPDATE
       retry_at=CASE WHEN excluded.level_no<spark_profile_queue.level_no THEN 0 ELSE spark_profile_queue.retry_at END,
       source_kind=CASE WHEN excluded.level_no<spark_profile_queue.level_no THEN excluded.source_kind ELSE spark_profile_queue.source_kind END,
       ready=CASE WHEN spark_profile_queue.level_no=4 AND excluded.level_no=4
          THEN least(greatest(spark_profile_queue.ready,excluded.ready),spark_profile_queue.first_seen+"""
        + str(p.daily.max_merge_minutes * 60)
        + """,spark_profile_queue.due-60)
          ELSE least(spark_profile_queue.ready,excluded.ready) END,
       level_no=least(spark_profile_queue.level_no,excluded.level_no),
       first_seen=least(spark_profile_queue.first_seen,excluded.first_seen),
       last_seen=greatest(spark_profile_queue.last_seen,excluded.last_seen),
       due=least(spark_profile_queue.due,excluded.due),
       state=CASE WHEN spark_profile_queue.state='failed' AND excluded.last_seen>spark_profile_queue.last_seen THEN 'queued' ELSE spark_profile_queue.state END,
       failures=CASE WHEN excluded.last_seen>spark_profile_queue.last_seen THEN 0 ELSE spark_profile_queue.failures END,
       signal_key=excluded.signal_key""",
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
            f"""SELECT a.owner_id,a.accessed,s.value IS NOT NULL AND s.value<>'null', q.owner_id IS NOT NULL OR d.owner_id IS NOT NULL OR {dirty}
          FROM spark_profile_activity a LEFT JOIN spark_site_settings s ON s.owner_id=a.owner_id AND s.key='published'
          LEFT JOIN spark_site_pending d ON d.owner_id=a.owner_id LEFT JOIN spark_profile_queue q ON q.owner_id=a.owner_id
          WHERE a.owner_id LIKE %s AND a.accessed>a.consumed ORDER BY a.accessed LIMIT 500""",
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
                """UPDATE spark_profile_activity SET consumed=v.ts::double precision
            FROM (VALUES %s) AS v(k,ts) WHERE owner_id=v.k""",
                [(r[0], r[1]) for r in rows],
            )


def reconcile(cur, tenant, p, now):
    # Rebuild a lost local outbox entry from unconfirmed change records.
    for data in ("baseline", "extended"):
        cur.execute(
            """SELECT l.owner_id,min(extract(epoch from l.created_at)),max(extract(epoch from l.created_at)),
            min(CASE WHEN l.operation='DELETE' THEN -1 ELSE 3 END)
            FROM spark_site_change_log l LEFT JOIN spark_profile_queue q ON q.owner_id=l.owner_id
            WHERE l.owner_id LIKE %s AND l.confirmed_at IS NULL AND q.owner_id IS NULL
            GROUP BY l.owner_id""",
            (prefix(tenant, data) + "%",),
        )
        enqueue(
            cur,
            tenant,
            p,
            [(k, data, n, "reconcile", f, t, str(t)) for k, f, t, n in cur],
            now,
        )


def safety(cur, tenant, p, now):
    for data in ("baseline", "extended"):
        cur.execute(
            """SELECT d.owner_id,extract(epoch from d.changed_at AT TIME ZONE 'UTC')
          FROM spark_site_pending d LEFT JOIN spark_profile_queue q ON q.owner_id=d.owner_id
          WHERE d.owner_id LIKE %s AND d.priority=0 AND (q.owner_id IS NULL OR q.level_no>=0)
          LIMIT 500""",
            (prefix(tenant, data) + "%",),
        )
        enqueue(
            cur, tenant, p, [(k, data, -1, "safety", t, t, str(t)) for k, t in cur], now
        )


def enqueue_config_changes(cur, tenant):
    # Deployment check runs once at scheduler startup, outside the polling loop.
    cur.execute(
        """INSERT INTO spark_site_pending(owner_id,changed_at,priority)
        SELECT owner_id,current_timestamp AT TIME ZONE 'UTC',2 FROM spark_site_settings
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
        """INSERT INTO spark_site_pending(owner_id,changed_at,priority)
        SELECT DISTINCT m.owner_id,current_timestamp AT TIME ZONE 'UTC',2
        FROM spark_memory_compute_state m
        WHERE m.next_compute_at<=current_timestamp AND m.owner_id LIKE %s
        AND EXISTS (SELECT 1 FROM spark_site_settings s WHERE s.owner_id=m.owner_id AND s.key='spark_keys')
        AND NOT EXISTS (SELECT 1 FROM spark_site_settings s WHERE s.owner_id=m.owner_id AND s.key='clock' AND s.value<>'null')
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
            """SELECT d.owner_id,d.priority,extract(epoch from d.changed_at AT TIME ZONE 'UTC'),a.accessed,
             (SELECT min(extract(epoch from l.created_at)) FROM spark_site_change_log l WHERE l.owner_id=d.owner_id AND l.confirmed_at IS NULL)
          FROM spark_site_pending d LEFT JOIN spark_profile_activity a ON a.owner_id=d.owner_id
          WHERE d.owner_id LIKE %s AND NOT EXISTS(SELECT 1 FROM spark_profile_queue q WHERE q.owner_id=d.owner_id AND q.batch IS NOT NULL AND d.priority<>0 AND q.level_no>=5)""",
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
        "SELECT min(started) FROM spark_profile_batch WHERE tenant=%s", (tenant,)
    )
    launched = cur.fetchone()[0] or 0
    cur.execute(
        f"""SELECT f.uid,min(f.rank_no),min(f.stamp),max(f.stamp),max(a.accessed)
        FROM (
          SELECT uid,CASE WHEN del_flag=1 THEN -1 ELSE 4 END rank_no,extract(epoch from update_time::timestamptz) stamp
          FROM {PROFILE} WHERE is_flash=0 OR is_flash IS NULL
          UNION ALL SELECT uid,CASE WHEN del_flag=1 THEN -1 WHEN type=1 THEN 4 ELSE 3 END,
          extract(epoch from update_time::timestamptz) FROM {FEED} WHERE is_flash=0 OR is_flash IS NULL
        ) f LEFT JOIN spark_profile_activity a ON a.owner_id=%s||f.uid::text
        LEFT JOIN spark_site_settings s ON s.owner_id=%s||f.uid::text AND s.key='instance'
        LEFT JOIN spark_profile_queue q ON q.owner_id=s.owner_id
        WHERE f.rank_no=-1 OR f.stamp>=%s OR (s.owner_id IS NOT NULL AND (q.batch IS NULL OR q.level_no<5))
        GROUP BY f.uid""",
        (pre, pre, launched),
    )
    enqueue(
        cur,
        tenant,
        p,
        [
            (
                pre + str(uid),
                "extended",
                min(rank, 2) if (a or 0) >= recent else rank,
                "spark",
                first,
                last,
                str(last),
            )
            for uid, rank, first, last, a in cur
        ],
        now,
    )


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
):
    where = ["tenant=%s"]
    args = [tenant]
    if kind:
        where.append("uid IS NULL" if kind == "timer" else "uid IS NOT NULL")
    if day or since:
        start = datetime.combine(day or since, datetime.min.time(), TZ)
        where.append("started>=%s")
        args.append(start.timestamp())
        if day:
            where.append("started<%s")
            args.append(start.timestamp() + 86400)
    for condition, value in [
        ("uid=%s", uid),
        ("state=%s", state),
        ("id<%s", before),
        ("batch=%s", batch),
    ]:
        if value is not None:
            where.append(condition)
            args.append(value)
    with transaction() as c:
        c.execute(
            "SELECT id,uid,dataset,batch,lane,level_no,source_kind,mode,state,first_seen,due,started,finished,version,attempt,calls,error,details FROM spark_profile_execution WHERE "
            + " AND ".join(where)
            + " ORDER BY id DESC LIMIT %s",
            (*args, limit + 1),
        )
        cols = [x.name for x in c.description]
        items = [dict(zip(cols, r)) for r in c]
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
            """SELECT state,level_no,count(*),min(first_seen),sum(CASE WHEN due<%s THEN 1 ELSE 0 END)
          FROM spark_profile_queue WHERE tenant=%s"""
            + (" AND uid=%s" if uid else "")
            + " GROUP BY state,level_no",
            (time(), tenant, uid) if uid else (time(), tenant),
        )
        queue = [
            dict(zip(("state", "level", "count", "oldest", "overdue"), r)) for r in c
        ]
        c.execute(
            """SELECT b.batch,b.started,b.total,count(q.owner_id) AS remaining,
            sum(CASE WHEN q.state='failed' THEN 1 ELSE 0 END) AS failures
            FROM spark_profile_batch b LEFT JOIN spark_profile_queue q ON b.tenant=q.tenant AND b.batch=q.batch
            WHERE b.tenant=%s GROUP BY b.batch,b.started,b.total ORDER BY b.started DESC LIMIT 20""",
            (tenant,),
        )
        batches = [
            dict(zip(("batch", "started", "total", "remaining", "failed"), r))
            for r in c
        ]
    return {
        "items": items[:limit],
        "next_before": items[limit - 1]["id"] if len(items) > limit else None,
        "queue": queue,
        "batches": batches,
    }
