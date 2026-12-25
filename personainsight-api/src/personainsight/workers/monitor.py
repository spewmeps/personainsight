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
        (start + timedelta(days=i)).date().isoformat(): dict(
            day=(start + timedelta(days=i)).date().isoformat(),
            timer_ok=0,
            timer_errors=0,
            changes=0,
            confirmed=0,
            published=0,
            users=0,
            failures=0,
        )
        for i in range(days)
    }
    owners = tuple(prefix(tenant, d) + "%" for d in ("baseline", "extended"))
    bounds = (*owners, start, now)
    day = "to_char(created_at AT TIME ZONE 'Asia/Shanghai','YYYY-MM-DD')"
    scope = "(owner_id LIKE %s OR owner_id LIKE %s) AND created_at BETWEEN %s AND %s"
    with transaction() as c:
        c.execute(
            f"""SELECT {day},count(*),count(confirmed_at) FROM spark_site_change_log
            WHERE {scope} GROUP BY 1""",
            bounds,
        )
        for key, total, confirmed in c:
            series[key].update(changes=total, confirmed=confirmed)
        c.execute(
            f"""SELECT {day},count(CASE WHEN state='succeeded' THEN 1 END),
            count(DISTINCT CASE WHEN state='succeeded' THEN split_part(owner_id,':',2) END),
            count(CASE WHEN state<>'succeeded' THEN 1 END)
            FROM spark_memory_sync_audit WHERE {scope}
            AND state IN ('succeeded','failed','retry_wait','error') GROUP BY 1""",
            bounds,
        )
        for key, published, users, failures in c:
            series[key].update(published=published, users=users, failures=failures)
        window = (tenant, start.timestamp(), now.timestamp())
        c.execute(
            """SELECT source_kind,state,count(*),max(started)
            FROM spark_profile_execution WHERE tenant=%s AND started BETWEEN %s AND %s
            AND uid IS NULL GROUP BY source_kind,state ORDER BY 4 DESC""",
            window,
        )
        timers = [dict(kind=k, state=s, count=n, last=t) for k, s, n, t in c]
        c.execute(
            """SELECT to_char(to_timestamp(started) AT TIME ZONE 'Asia/Shanghai','YYYY-MM-DD'),
            count(CASE WHEN state='succeeded' THEN 1 END),
            count(CASE WHEN state IN ('error','failed','interrupted') THEN 1 END)
            FROM spark_profile_execution WHERE tenant=%s AND started BETWEEN %s AND %s
            AND uid IS NULL GROUP BY 1""",
            window,
        )
        for key, ok, errors in c:
            series[key].update(timer_ok=ok, timer_errors=errors)
        # Only final successes and outstanding tasks count. A retry is not another deadline.
        c.execute(
            """SELECT level_no,count(*),sum(on_time),sum(outstanding) FROM (
            SELECT level_no, CASE WHEN finished<=due THEN 1 ELSE 0 END AS on_time,
            0 AS outstanding FROM spark_profile_execution WHERE tenant=%s AND due BETWEEN %s AND %s
            AND state='succeeded' AND level_no>=0 AND finished IS NOT NULL
            UNION ALL SELECT level_no,0,1 FROM spark_profile_queue WHERE tenant=%s
            AND due BETWEEN %s AND %s AND level_no>=0
            ) AS events GROUP BY level_no ORDER BY level_no""",
            window * 2,
        )
        deadlines = [dict(level=k, total=n, timely=t, pending=p) for k, n, t, p in c]
    return dict(
        as_of=now.timestamp(),
        daily=list(series.values()),
        timers=timers,
        deadlines=deadlines,
    )
