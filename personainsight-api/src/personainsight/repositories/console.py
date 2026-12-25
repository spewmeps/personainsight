"""Scoped SQL for console sources, activities and conversations."""

from personainsight.core.config import encode
from personainsight.engine.lifecycle.policy import category, evaluate
from personainsight.engine.profiles import block_filter
from personainsight.repositories.database import transaction


def rows(cur):
    names = [x.name for x in cur.description]
    return [dict(zip(names, r, strict=True)) for r in cur]


def source_sql(site, view):
    docs = site.visible()
    states = evaluate(docs, site.now)
    blocked = block_filter(site.get("blocked", []))
    allowed = {
        k: [category(r) or "基本信息", states[k]]
        for k, r in docs.items()
        if (k == site.identity_id) == (view == "archive") and not blocked(encode(r))
    }
    return (
        """SELECT d.id, a.value->>0 AS kind,a.value->>1 AS state,d.body AS content,
        first_log.created_at AS created_at,last_log.created_at AS updated_at,
        (d.body::json->>'occurred_at')::timestamptz AS event_at,
        coalesce(first_log.created_at=first_log.confirmed_at,false) AS backfilled,
        m.source_version,m.synced_version,CASE WHEN m.source_version=m.synced_version THEN 'succeeded' ELSE 'queued' END AS sync_state
        FROM spark_persona_core_source_record d JOIN json_each(%s::json) a ON a.key=d.id
        JOIN spark_persona_core_sync_source_state m ON m.owner_id=d.owner_id AND m.source_id=d.id
        LEFT JOIN spark_persona_core_source_change_log first_log ON first_log.owner_id=d.owner_id AND first_log.source_id=d.id AND first_log.source_version=1
        LEFT JOIN spark_persona_core_source_change_log last_log ON last_log.owner_id=d.owner_id AND last_log.source_id=d.id AND last_log.source_version=m.source_version
        WHERE d.owner_id=%s""",
        [encode(allowed), site.owner],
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
REQUEST_SQL = """SELECT r.id::text AS id,coalesce(c.request_type,r.method) AS kind,r.status_code::text AS state,
    r.created_at,r.method||' '||r.path AS content,r.latency_ms,r.auth_type,c.trace_id,c.task_id,c.business_user_id,c.dataset
    FROM spark_persona_core_audit_request_log r LEFT JOIN spark_persona_core_audit_request_context c ON c.request_id=r.id WHERE """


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
