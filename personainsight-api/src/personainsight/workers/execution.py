"""Share the scheduler's per-owner lease with foreground and legacy Spark runs."""

import logging
from threading import Event, Thread
from time import time

from personainsight.core.config import encode, number
from personainsight.repositories.database import transaction
from personainsight.workers.backlog import prefix
from personainsight.workers.diagnostics import diagnostic


def admission(cur, tenant):
    cur.execute("SELECT pg_advisory_xact_lock(2015,hashtext(%s))", (tenant,))


def claim(tenant, uid, kind, ttl):
    owner = prefix(tenant, "extended") + uid
    with transaction() as cur:
        admission(cur, tenant)
        now = time()
        cur.execute(
            "SELECT execution_id,expires_at FROM spark_persona_core_schedule_lease WHERE owner_id=%s FOR UPDATE",
            (owner,),
        )
        previous = cur.fetchone()
        if previous:
            if previous[1] > now:
                return None
            cur.execute(
                "UPDATE spark_persona_core_schedule_execution SET state='interrupted',finished_at=%s WHERE id=%s AND state='running'",
                (now, previous[0]),
            )
            cur.execute(
                "DELETE FROM spark_persona_core_schedule_lease WHERE execution_id=%s",
                (previous[0],),
            )
        cur.execute(
            """INSERT INTO spark_persona_core_schedule_execution
            (tenant_id,owner_id,user_id,dataset,source_kind,state,started_at)
            VALUES (%s,%s,%s,'extended',%s,'running',%s) RETURNING id""",
            (tenant, owner, uid, kind, now),
        )
        run = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO spark_persona_core_schedule_lease VALUES(%s,%s,%s,%s)",
            (run, tenant, owner, now + ttl),
        )
        return run


def renew(stop, run, ttl):
    while not stop.wait(ttl / 3):
        try:
            with transaction() as cur:
                now = time()
                cur.execute(
                    "UPDATE spark_persona_core_schedule_lease SET expires_at=%s WHERE execution_id=%s AND expires_at>%s",
                    (now + ttl, run, now),
                )
                if not cur.rowcount:
                    return
        except Exception as exc:  # noqa: BLE001 - publication checks expiry
            logging.getLogger(__name__).warning(
                "任务 %s 续期失败，%s", run, diagnostic(exc, "续期")
            )


def finish(tenant, run, result):
    with transaction() as cur:
        admission(cur, tenant)
        now = time()
        cur.execute(
            "DELETE FROM spark_persona_core_schedule_lease WHERE execution_id=%s AND tenant_id=%s AND expires_at>%s",
            (run, tenant, now),
        )
        if not cur.rowcount:
            raise RuntimeError("同步任务已过期")
        cur.execute(
            """UPDATE spark_persona_core_schedule_execution SET state=%s,finished_at=%s,
            version=%s,error_message=%s,details=%s WHERE id=%s""",
            (
                result["state"],
                now,
                result.get("version"),
                result.get("error"),
                encode(
                    {
                        k: result[k]
                        for k in ("changes", "skipped", "issues")
                        if k in result
                    }
                ),
                run,
            ),
        )


def execute(tenant, uid, kind, work):
    ttl = max(30, number("MEM0_LEASE_SECONDS", 120))
    run = claim(tenant, uid, kind, ttl)
    if run is None:
        return {"state": "busy", "error": "该用户已有同步任务，跳过本次处理"}
    stop = Event()
    heartbeat = Thread(target=renew, args=(stop, run, ttl), daemon=True)
    result = {"state": "interrupted"}
    try:
        heartbeat.start()
        result = work(run)
    except Exception as exc:  # noqa: BLE001 - store only sanitized failures
        result = {"state": "failed", "error": diagnostic(exc, "用户同步")}
    finally:
        stop.set()
        if heartbeat.is_alive():
            heartbeat.join()
        finish(tenant, run, result)
    return result
