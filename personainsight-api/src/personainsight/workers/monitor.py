"""Read-only, tenant-scoped dashboard totals. No client-side history scans."""

from datetime import datetime, timedelta

from personainsight.core.config import TZ
from personainsight.repositories.database import transaction
from personainsight.workers.backlog import prefix


def summary(tenant, days):
    now = datetime.now(TZ)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
        days=days - 1
    )
    series = {
        (start + timedelta(days=i)).date().isoformat(): {
            "day": (start + timedelta(days=i)).date().isoformat(),
            "timer_ok": 0,
            "timer_errors": 0,
            "changes": 0,
            "confirmed": 0,
            "published": 0,
            "users": 0,
            "failures": 0,
        }
        for i in range(days)
    }
    owners = tuple(prefix(tenant, d) + "%" for d in ("baseline", "extended"))
    bounds = (*owners, start, now)
    day = "to_char(created_at AT TIME ZONE 'Asia/Shanghai','YYYY-MM-DD')"
    scope = "(owner_id LIKE %s OR owner_id LIKE %s) AND created_at BETWEEN %s AND %s"
    with transaction() as c:
        c.execute(
            f"""SELECT {day},count(*),count(confirmed_at) FROM spark_persona_core_source_change_log
            WHERE {scope} GROUP BY 1""",
            bounds,
        )
        for key, total, confirmed in c:
            series[key].update(changes=total, confirmed=confirmed)
        c.execute(
            f"""SELECT {day},count(CASE WHEN state='succeeded' THEN 1 END),
            count(DISTINCT CASE WHEN state='succeeded' THEN split_part(owner_id,':',2) END),
            count(CASE WHEN state<>'succeeded' THEN 1 END)
            FROM spark_persona_core_sync_audit_log WHERE {scope}
            AND state IN ('succeeded','failed','retry_wait','error') GROUP BY 1""",
            bounds,
        )
        for key, published, users, failures in c:
            series[key].update(published=published, users=users, failures=failures)
        window = (tenant, start.timestamp(), now.timestamp())
        c.execute(
            """SELECT source_kind,state,count(*),max(started_at),max(CASE WHEN seq=1 THEN error_message END)
            FROM (SELECT source_kind,state,started_at,error_message,
                row_number() OVER(PARTITION BY source_kind,state ORDER BY started_at DESC,id DESC) seq
                FROM spark_persona_core_schedule_execution WHERE tenant_id=%s AND started_at BETWEEN %s AND %s
                AND user_id IS NULL) recent GROUP BY source_kind,state ORDER BY 4 DESC""",
            window,
        )
        timers = [
            {"kind": k, "state": s, "count": n, "last": t, "error": e}
            for k, s, n, t, e in c
        ]
        c.execute(
            """SELECT to_char(to_timestamp(started_at) AT TIME ZONE 'Asia/Shanghai','YYYY-MM-DD'),
            count(CASE WHEN state='succeeded' THEN 1 END),
            count(CASE WHEN state IN ('error','failed','interrupted') THEN 1 END)
            FROM spark_persona_core_schedule_execution WHERE tenant_id=%s AND started_at BETWEEN %s AND %s
            AND user_id IS NULL GROUP BY 1""",
            window,
        )
        for key, ok, errors in c:
            series[key].update(timer_ok=ok, timer_errors=errors)
        # Only final successes and outstanding tasks count. A retry is not another deadline.
        c.execute(
            """SELECT priority_level,count(*),sum(on_time),sum(outstanding) FROM (
            SELECT priority_level, CASE WHEN finished_at<=due_at THEN 1 ELSE 0 END AS on_time,
            0 AS outstanding FROM spark_persona_core_schedule_execution WHERE tenant_id=%s AND due_at BETWEEN %s AND %s
            AND state='succeeded' AND priority_level>=0 AND finished_at IS NOT NULL
            UNION ALL SELECT priority_level,0,1 FROM spark_persona_core_schedule_queue WHERE tenant_id=%s
            AND due_at BETWEEN %s AND %s AND priority_level>=0
            ) AS events GROUP BY priority_level ORDER BY priority_level""",
            window * 2,
        )
        deadlines = [
            {"level": k, "total": n, "timely": t, "pending": p} for k, n, t, p in c
        ]
    return {
        "as_of": now.timestamp(),
        "daily": list(series.values()),
        "timers": timers,
        "deadlines": deadlines,
    }
