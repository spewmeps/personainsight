"""Scoped SQL for console sources, activities and conversations."""

from personainsight.core.config import encode
from personainsight.engine.lifecycle.policy import category, evaluate
from personainsight.engine.profiles import block_filter
from personainsight.repositories.database import transaction


def rows(cur):
    names = [x.name for x in cur.description]
    return [dict(zip(names, r, strict=True)) for r in cur]


def generation_tasks(cur, tenant, owner, uid, section, offset, limit):
    scope = (tenant, owner, uid)
    cur.execute(
        """SELECT source_kind,priority_level,first_seen_at,ready_at,due_at,
                  retry_at,failure_count,state,batch_id
           FROM spark_persona_core_schedule_queue
           WHERE tenant_id=%s AND owner_id=%s AND user_id=%s AND dataset='extended'""",
        scope,
    )
    pending = next(iter(rows(cur)), None)
    if not pending:
        cur.execute(
            """SELECT extract(epoch from changed_at AT TIME ZONE 'UTC') AS first_seen_at,
                      priority FROM spark_persona_core_sync_pending_user WHERE owner_id=%s""",
            (owner,),
        )
        pending = next(iter(rows(cur)), None)
        if pending:
            pending.update(state="unscanned", source_kind="local")
    changes = """FROM spark_persona_core_source_change_log
                 WHERE owner_id=%s AND confirmed_at IS NULL"""
    cur.execute("SELECT count(*) " + changes, (owner,))
    change_count = cur.fetchone()[0]
    completed = """FROM spark_persona_core_schedule_execution
                   WHERE tenant_id=%s AND owner_id=%s AND user_id=%s AND dataset='extended'
                   AND state IN ('succeeded','partial')"""
    cur.execute("SELECT count(*) " + completed, scope)
    processed = cur.fetchone()[0]
    items = []
    if section == "processed":
        cur.execute(
            """SELECT id,source_kind,state,priority_level,started_at,finished_at,
                      model_call_count,attempt_count,batch_id,error_message """
            + completed
            + " ORDER BY id DESC LIMIT %s OFFSET %s",
            (*scope, limit, offset),
        )
        items = rows(cur)
    elif section == "pending" and change_count:
        cur.execute(
            """SELECT event_no,source_id,source_version,operation,
                      extract(epoch from created_at) AS created """
            + changes
            + " ORDER BY event_no DESC LIMIT %s OFFSET %s",
            (owner, limit, offset),
        )
        items = rows(cur)
    return {
        "pending": pending,
        "change_count": change_count,
        "processed": processed,
        "items": items,
    }


def source_metadata(docs, now, blocked_terms, *, archive=False):
    states = evaluate(docs, now)
    blocked = block_filter(blocked_terms)
    for key, doc in docs.items():
        if (key == "profile:P01:v1") == archive and not (
            blocked_terms and blocked(encode(doc))
        ):
            yield key, category(doc) or "基本信息", states[key]


def source_sql(site, view):
    allowed = {
        key: [kind, state]
        for key, kind, state in source_metadata(
            site.visible(), site.now, site.get("blocked", []), archive=view == "archive"
        )
    }
    return source_query(allowed, site.owner)


def source_query(allowed, owner=None):
    # Source IDs are local to an owner. Match both columns for a shared list.
    if owner is None:
        user = "split_part(d.owner_id,':',2) AS uid,"
        join = "a.value->>2=d.owner_id AND a.value->>3=d.id"
        where = ""
        args = [encode(allowed)]
    else:
        user = ""
        join = "a.key=d.id"
        where = "WHERE d.owner_id=%s"
        args = [encode(allowed), owner]
    return (
        f"""SELECT {user} d.id, a.value->>0 AS kind,a.value->>1 AS state,d.body AS content,
        first_log.created_at AS created_at,last_log.created_at AS updated_at,
        (d.body::json->>'occurred_at')::timestamptz AS event_at,
        coalesce(first_log.created_at=first_log.confirmed_at,false) AS backfilled,
        m.source_version,m.synced_version,CASE WHEN m.source_version=m.synced_version THEN 'succeeded' ELSE 'queued' END AS sync_state
        FROM spark_persona_core_source_record d JOIN json_each(%s::json) a ON {join}
        JOIN spark_persona_core_sync_source_state m ON m.owner_id=d.owner_id AND m.source_id=d.id
        LEFT JOIN spark_persona_core_source_change_log first_log ON first_log.owner_id=d.owner_id AND first_log.source_id=d.id AND first_log.source_version=1
        LEFT JOIN spark_persona_core_source_change_log last_log ON last_log.owner_id=d.owner_id AND last_log.source_id=d.id AND last_log.source_version=m.source_version
        {where}""",
        args,
    )


OPERATIONS = {
    "jobs": """SELECT j.version AS id,'同步任务' AS kind,j.state,j.created_at,j.updated_at,j.attempt_count AS attempt,j.next_retry_at AS next_retry,j.error_message AS error,
        coalesce(j.error_message,j.version) AS content FROM spark_persona_core_sync_task j WHERE j.owner_id=%s""",
    "pending": """SELECT 'pending' AS id,'待处理队列' AS kind,'queued' AS state,changed_at AT TIME ZONE 'UTC' AS created_at,
        priority,CASE priority WHEN 0 THEN '撤回或权限变更' WHEN 1 THEN '常规变更' ELSE '维护对账' END AS content FROM spark_persona_core_sync_pending_user WHERE owner_id=%s""",
    "changes": """SELECT event_no::text AS id,operation AS kind,CASE WHEN confirmed_at IS NULL THEN 'queued' ELSE 'succeeded' END AS state,
        created_at,confirmed_at AS updated_at,source_id AS content,source_id,source_version,coalesce(created_at=confirmed_at,false) AS backfilled FROM spark_persona_core_source_change_log WHERE owner_id=%s""",
    "deletions": """SELECT memory_id AS id,'删除补偿' AS kind,CASE WHEN completed_at IS NULL THEN 'queued' ELSE 'succeeded' END AS state,
        created_at,completed_at AS updated_at,memory_id AS content FROM spark_persona_core_memory_delete_task WHERE owner_id=%s""",
    "audits": """SELECT audit_id::text AS id,'同步审计' AS kind,state,created_at,counters AS content,watermark,version,error_message AS error FROM spark_persona_core_sync_audit_log WHERE owner_id=%s""",
}


def conversation_sql(site):
    """Limit the grouping input to visible, consented user turns."""
    blocked = block_filter(site.get("blocked", []))
    keys = tuple(
        key
        for key, doc in site.visible().items()
        if key.startswith("chat:")
        and category(doc) == "AI助手提问"
        and doc.get("role") == "user"
        and doc.get("consent") is True
        and doc.get("session_id")
        and not blocked(encode(doc))
    )
    return (
        """
        SELECT d.id AS source_id, d.body::json->>'session_id' AS id,
            d.body::json->>'content' AS content, d.body::json->>'topic' AS topic,
            d.body::json->>'project' AS project, d.body::json->>'task_id' AS task_id,
            d.body::json->>'source_article' AS source_article,
            (d.body::json->>'occurred_at')::timestamptz AS event_at,
            l.created_at, d.ordinal
        FROM spark_persona_core_source_record d LEFT JOIN spark_persona_core_source_change_log l
          ON l.owner_id=d.owner_id AND l.source_id=d.id AND l.source_version=1
        WHERE d.owner_id=%s AND d.id IN %s""",
        [site.owner, keys or ("",)],
    )


def conversations(base, args, item, limit, offset):
    # Both counters reflect matching turns, before session pagination.
    ranked = (
        """SELECT *,row_number() OVER(PARTITION BY id ORDER BY event_at DESC,ordinal DESC) AS pos,
        count(*) OVER(PARTITION BY id) AS questions,
        min(event_at) OVER(PARTITION BY id) AS started_at"""
        + base
    )
    with transaction() as cur:
        cur.execute("SELECT count(distinct id),count(*)" + base, args)
        count, total = cur.fetchone()
        cur.execute(
            """SELECT id,topic,content,questions,started_at,event_at FROM ("""
            + ranked
            + """) ranked WHERE pos=1 ORDER BY event_at DESC,id LIMIT %s OFFSET %s""",
            [*args, limit, offset],
        )
        result = rows(cur)
        if item and result:
            cur.execute(
                "SELECT source_id,content,topic,project,task_id,source_article,event_at,created_at"
                + base
                + " ORDER BY event_at,ordinal",
                args,
            )
            result[0]["turns"] = rows(cur)
    return {"count": count, "question_count": total, "results": result}
