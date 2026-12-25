"""Admin read models scoped by business ID, tenant and dataset."""

import json
import os
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from auth import require_admin
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, ValidationError
from server_state import get_memory_instance

from backend.common.config import ACCOUNTS, TZ, digest, encode
from backend.lifecycle.policy import category, deadline, evaluate
from backend.server.user_summary import summarize, user_row
from backend.storage.database import owner_id, transaction
from backend.storage.knowledge import LEVELS, restore
from backend.storage.observations import CATEGORIES
from backend.sync import policy, policy_store
from backend.sync.worker import Site, block_filter

router = APIRouter(prefix="/site/console", dependencies=[Depends(require_admin)])
Dataset = Literal["baseline", "extended"]
VIEWS = {
    "sources",
    "timeline",
    "archive",
    "memories",
    "facts",
    "notes",
    "observations",
    "profiles",
    "jobs",
    "changes",
    "deletions",
    "audits",
    "requests",
    "pending",
    "messages",
}
LEVEL = {
    "facts": "fact",
    "notes": "memory",
    "observations": "observation",
    "profiles": "profile",
}


def registry():
    tenant = os.getenv("MEM0_TENANT", "demo")
    records = {
        owner_id(digest([tenant, data, None]), uid): (uid, user, data)
        for data in ("extended", "baseline")
        for user, uid in ACCOUNTS.items()
    }
    with transaction() as cur:
        prefix = digest([tenant, "extended", None]) + ":"
        cur.execute(
            "SELECT owner_id FROM site_settings WHERE key='spark_keys' AND owner_id LIKE %s",
            (prefix + "%",),
        )
        for (key,) in cur:
            uid = key[len(prefix) :]
            records.setdefault(key, (uid, uid, "extended"))
        cur.execute(
            "SELECT owner_id,value FROM site_settings WHERE key='instance' AND owner_id IN %s",
            (tuple(records),),
        )
        for owner, raw in cur.fetchall():
            uid, user, data = records[owner]
            scope = digest([tenant, data, uid, json.loads(raw)])
            yield uid, user, data, f"{uid}-{data}-{scope[:16]}"


@router.get("/options")
def options():
    return {
        "accounts": [
            {"uid": uid, "dataset": data, "subject": subject}
            for uid, _, data, subject in registry()
        ],
        "sources": list(CATEGORIES) + ["基本信息"],
    }


@contextmanager
def account(request, uid, dataset):
    match = next((r for r in registry() if r[0] == uid and r[2] == dataset), None)
    if not match:
        raise HTTPException(404, "当前租户没有该用户或数据集")
    with registered_site(match) as site:
        request.state.site_subject = site.subject
        yield site


@contextmanager
def registered_site(match):
    site = Site(match[1], match[2])
    with closing(site.db), closing(site.engine):
        if site.subject != match[3]:
            raise HTTPException(409, "用户实例已变化，请刷新")
        revision = site.revision()
        yield site
        if site.revision() != revision:
            raise HTTPException(409, "数据已变化，请刷新")


def published(site):
    try:
        return site.manifest()["memories"]
    except RuntimeError:
        raise HTTPException(409, "当前版本尚未发布，请查看同步任务") from None


def rows(cur):
    names = [x.name for x in cur.description]
    return [dict(zip(names, r, strict=True)) for r in cur]


def table():
    return get_memory_instance().vector_store.collection_name


def verified(mid, payload, claims):
    try:
        return restore(claims[mid], {"memory": payload["data"], "metadata": payload})
    except (KeyError, RuntimeError):
        raise HTTPException(409, "索引与发布清单不一致，请先对账") from None


@router.get("/users")
def users():
    now = datetime.now(TZ)
    entries = []
    for match in list(registry()):
        if match[2] == "extended":
            with registered_site(match) as site:
                entries.append(user_row(site, now))
    return summarize(entries, now)


@router.get("/overview")
def overview(request: Request, uid: str, dataset: Dataset = "extended"):
    with account(request, uid, dataset) as site:
        version = site.version()
        status = site.sync_status(version)
        docs = site.visible()
        pub = site.get("published") or {}
        counts = {k: 0 for k in LEVELS}
        profiles = []
        current = pub.get("version") == version
        if current:
            for entry in pub["memories"].values():
                counts[entry["kind"]] += 1
            for mid, p in site.execute(
                f"SELECT id,payload FROM {table()} WHERE subject=%s AND payload->>'knowledge_level'='profile' ORDER BY id",
                (site.subject,),
            ):
                claim = verified(mid, p, pub["memories"])
                profiles.append(
                    {
                        "id": mid,
                        "type": claim["field"],
                        "text": claim["text"],
                        "refs": len(claim["refs"]),
                    }
                )
        blocked = block_filter(site.get("blocked", []))
        visible = {k: r for k, r in docs.items() if not blocked(encode(r))}
        return {
            "uid": uid,
            "dataset": dataset,
            "counts": counts,
            "sources": len(visible) - int(site.identity_id in visible),
            "profiles": profiles,
            "current": current,
            "sync": status,
            "as_of": site.now,
            "identity": visible.get(site.identity_id, {}),
        }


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
        FROM site_docs d JOIN json_each(%s::json) a ON a.key=d.id
        JOIN memory_sync_state m ON m.owner_id=d.owner_id AND m.source_id=d.id
        LEFT JOIN site_change_log first_log ON first_log.owner_id=d.owner_id AND first_log.source_id=d.id AND first_log.source_version=1
        LEFT JOIN site_change_log last_log ON last_log.owner_id=d.owner_id AND last_log.source_id=d.id AND last_log.source_version=m.source_version
        WHERE d.owner_id=%s""",
        [encode(allowed), site.owner],
    )


OPERATIONS = {
    "jobs": """SELECT j.version AS id,'同步任务' AS kind,j.state,j.created_at,j.updated_at,j.attempt,j.next_retry,j.error,
        coalesce(j.error,j.version) AS content FROM site_jobs j WHERE j.owner_id=%s""",
    "pending": """SELECT 'pending' AS id,'待处理队列' AS kind,'queued' AS state,changed_at AT TIME ZONE 'UTC' AS created_at,
        priority,CASE priority WHEN 0 THEN '撤回或权限变更' WHEN 1 THEN '常规变更' ELSE '维护对账' END AS content FROM site_pending WHERE owner_id=%s""",
    "changes": """SELECT event_no::text AS id,operation AS kind,CASE WHEN confirmed_at IS NULL THEN 'queued' ELSE 'succeeded' END AS state,
        created_at,confirmed_at AS updated_at,source_id AS content,source_id,source_version,coalesce(created_at=confirmed_at,false) AS backfilled FROM site_change_log WHERE owner_id=%s""",
    "deletions": """SELECT memory_id AS id,'删除补偿' AS kind,CASE WHEN completed_at IS NULL THEN 'queued' ELSE 'succeeded' END AS state,
        created_at,completed_at AS updated_at,memory_id AS content FROM memory_delete_task WHERE owner_id=%s""",
    "audits": """SELECT audit_id::text AS id,'同步审计' AS kind,state,created_at,counters AS content,watermark,version,error FROM memory_sync_audit WHERE owner_id=%s""",
}
REQUEST_SQL = """SELECT r.id::text AS id,coalesce(c.request_type,r.method) AS kind,r.status_code::text AS state,
    r.created_at,r.method||' '||r.path AS content,r.latency_ms,r.auth_type,c.trace_id,c.task_id,c.business_user_id,c.dataset
    FROM request_logs r LEFT JOIN site_request_context c ON c.request_id=r.id WHERE """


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
        FROM site_docs d LEFT JOIN site_change_log l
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


def query_data(site, view, level, sources, semantic=""):
    claims = None
    if view == "requests":
        if site:
            sql, args = REQUEST_SQL + "c.subject=%s", [site.subject]
        else:
            sql, args = (
                REQUEST_SQL + "(c.subject IS NULL OR c.subject IN %s)",
                [tuple(r[3] for r in registry()) or ("",)],
            )
    elif view == "messages":
        sql, args = conversation_sql(site)
    elif view in OPERATIONS:
        sql, args = OPERATIONS[view], [site.owner]
    elif view in ("sources", "timeline", "archive"):
        sql, args = source_sql(site, view)
    else:
        claims = published(site)
        score = ""
        args = []
        if semantic:
            memory = get_memory_instance()
            vector = memory.embedding_model.embed(semantic, "search")
            score = ",1-(embedding <=> %s::vector) AS similarity"
            args.append(memory.vector_store.vector(vector))
        sql = f"""SELECT id,payload->>'knowledge_level' AS kind,payload->>'status' AS state,
            payload->>'data' AS content,(payload->>'created_at')::timestamptz AS created_at,
            (payload->>'updated_at')::timestamptz AS updated_at,
            coalesce(payload->>'occurred_at',payload->>'evidence_end_at')::timestamptz AS event_at,
            payload->>'direction' AS direction,payload{score} FROM {table()} WHERE subject=%s AND (payload->>'write_key') IS NOT NULL"""
        args.append(site.subject)
        level = LEVEL.get(view, level)
        if level:
            sql += " AND payload->>'knowledge_level'=%s"
            args.append(level)
        if sources:
            docs = site.visible()
            keys = {
                k for k, r in docs.items() if (category(r) or "基本信息") in sources
            }
            matches = tuple(
                mid for mid, c in claims.items() if keys.intersection(c["refs"])
            )
            sql += " AND id IN %s"
            args.append(matches or ("",))
    return sql, args, claims


def expand(site, item, claims):
    mid = item["id"]
    docs = site.visible()
    if claims is not None:
        refs = claims[mid]["refs"]
        item["evidence"] = [
            {"id": k, "kind": category(docs[k]) or "基本信息", "body": docs[k]}
            for k in refs
            if k in docs
        ]
        item["history"] = rows(
            site.execute(
                "SELECT event,created_at,updated_at FROM history WHERE memory_id=%s ORDER BY ordinal DESC LIMIT 100",
                (mid,),
            )
        )
        keys = set(refs)
    else:
        item["deadline"] = deadline(docs[mid])
        item["changes"] = rows(
            site.execute(
                "SELECT operation,source_version,created_at,confirmed_at FROM site_change_log WHERE owner_id=%s AND source_id=%s ORDER BY event_no DESC LIMIT 100",
                (site.owner, mid),
            )
        )
        keys = {mid}
        pub = site.get("published") or {}
        claims = pub.get("memories", {}) if pub.get("version") == site.version() else {}
    related = [
        k
        for k, c in claims.items()
        if k != mid
        and keys.intersection(c["refs"])
        and (len(keys) == 1 or c["kind"] != "fact")
    ]
    item["related"] = []
    if related:
        for key, p in site.execute(
            f"SELECT id,payload FROM {table()} WHERE subject=%s AND id IN %s ORDER BY id",
            (site.subject, tuple(related)),
        ):
            claim = verified(key, p, claims)
            item["related"].append(
                {"id": key, "kind": claim["kind"], "content": claim["text"]}
            )


@router.get("/records")
def records(
    request: Request,
    view: str,
    uid: str = "",
    dataset: Dataset = "extended",
    level: str = "",
    source: Annotated[list[str] | None, Query()] = None,
    state: str = "",
    keyword: str = Query("", max_length=300),
    start: date | None = None,
    end: date | None = None,
    clock: Literal["created_at", "updated_at", "event_at"] = "created_at",
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=250),
    item: str = "",
    sync_state: str = "",
    semantic: bool = False,
    threshold: float = Query(0, ge=0, le=1),
):
    from contextlib import nullcontext

    if end == date.max:
        end = None
    if (
        view not in VIEWS
        or (start and end and start > end)
        or (level and level not in LEVELS)
    ):
        raise HTTPException(400, "查询条件不正确")
    with (
        nullcontext(None)
        if view == "requests" and not uid
        else account(request, uid, dataset)
    ) as site:
        by_score = semantic and keyword.strip() and view in (*LEVEL, "memories")
        sql, args, claims = query_data(
            site, view, level, source, keyword if by_score else ""
        )
        filters = ["1=1"]
        raw = view in ("sources", "timeline", "archive")
        if (
            clock == "event_at"
            and not (raw or claims is not None or view == "messages")
            or clock == "updated_at"
            and view in ("pending", "audits", "requests", "messages")
        ):
            clock = "created_at"
        if item:
            filters.append("id=%s")
            args.append(item)
        if source and raw:
            filters.append("kind IN %s")
            args.append(tuple(source))
        if state and view != "messages":
            filters.append("state=%s")
            args.append(state)
        if sync_state and raw:
            filters.append("sync_state=%s")
            args.append(sync_state)
        if by_score:
            filters.append("similarity>=%s")
            args.append(threshold)
        elif keyword and view == "messages":
            filters.append(
                "strpos(lower(concat_ws(' ',id,topic,content,project,task_id,source_article)),lower(%s))>0"
            )
            args.append(keyword)
        elif keyword:
            search = (
                "concat_ws(' ',content,id,kind"
                + (
                    ",trace_id,task_id"
                    if view == "requests"
                    else ",version"
                    if view == "audits"
                    else ""
                )
                + ")"
            )
            filters.append(f"strpos(lower({search}),lower(%s))>0")
            args.append(keyword)
        for value, op in [(start, ">="), (end, "<")]:
            if value:
                bound = datetime.combine(value, datetime.min.time(), tzinfo=TZ)
                filters.append(f"{clock}{op}%s")
                args.append(bound if op == ">=" else bound + timedelta(days=1))
        base = " FROM (" + sql + ") scoped WHERE " + " AND ".join(filters)
        if view == "messages":
            return conversations(base, args, item, limit, offset)
        order = "event_at" if view == "timeline" else clock
        if by_score:
            order = "similarity"
        with transaction() as cur:
            metrics = ""
            if view == "requests":
                metrics = (
                    ",sum(case when state like '2%%' then 1 else 0 end),avg(latency_ms)"
                )
            cur.execute("SELECT count(*)" + metrics + base, args)
            count, *extra = cur.fetchone()
            cur.execute(
                "SELECT *"
                + base
                + f" ORDER BY {order} DESC NULLS LAST,id DESC LIMIT %s OFFSET %s",
                [*args, limit, offset],
            )
            result = rows(cur)
            if view == "requests" and item and result:
                cur.execute(
                    """SELECT request_input,response_output FROM site_request_payload
                    WHERE request_id=%s AND tenant=%s""",
                    (result[0]["id"], os.getenv("MEM0_TENANT", "demo")),
                )
                if payload := cur.fetchone():
                    result[0].update(request_input=payload[0], response_output=payload[1])
        for row in result:
            if claims is not None:
                p = row.pop("payload")
                verified(row["id"], p, claims)
                if item:
                    row["metadata"] = {
                        k: v
                        for k, v in p.items()
                        if k not in ("data", "text_lemmatized", "user_id")
                    }
            if raw:
                row["body"] = json.loads(row.pop("content"))
            if item and (raw or claims is not None):
                expand(site, row, claims)
            if item and site:
                row["subject"] = site.subject
        return {"count": count, "results": result, "metrics": extra}


@router.get("/profile-executions")
def profile_executions(
    uid: str | None = Query(None, pattern=r"^\d{1,20}$"),
    state: str | None = Query(None, max_length=32),
    before: int | None = Query(None, gt=0),
    batch: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    kind: Literal["timer", "user"] | None = None,
    day: date | None = None,
    since: date | None = None,
):
    """Tenant-scoped execution history and live backlog. Unix times are seconds."""
    from backend.sync.backlog import history

    return history(
        os.getenv("MEM0_TENANT", "demo"),
        uid,
        state,
        before,
        limit,
        batch,
        kind,
        day,
        since,
    )


@router.get("/profile-summary")
def profile_summary(days: int = Query(7, ge=1, le=90)):
    from backend.sync.monitor import summary

    return summary(os.getenv("MEM0_TENANT", "demo"), days)


class PolicyUpdate(BaseModel):
    revision: int = Field(ge=0)
    fingerprint: str = Field(min_length=64, max_length=64)
    config: policy.Policy | None = None
    restore: int | None = Field(None, ge=0)


@router.get("/profile-policy")
def get_profile_policy():
    return policy_store.snapshot(os.getenv("MEM0_TENANT", "demo"))


@router.put("/profile-policy")
def update_profile_policy(
    body: PolicyUpdate,
    request: Request,
    admin: Annotated[object, Depends(require_admin)],
):
    if (body.config is None) == (body.restore is None):
        raise HTTPException(422, "请提交一份配置或指定回滚版本")
    actor = (
        getattr(admin, "email", None)
        if getattr(request.state, "auth_type", None) != "admin_api_key"
        else "管理员 API"
    )
    try:
        version = policy_store.publish(
            os.getenv("MEM0_TENANT", "demo"),
            actor or "管理员",
            body.revision,
            body.fingerprint,
            body.config,
            body.restore,
        )
    except policy_store.Conflict as exc:
        raise HTTPException(409, "策略已被其他管理员修改，请重新加载后再编辑") from exc
    except (ValidationError, ValueError) as exc:
        raise HTTPException(422, str(exc)[:300]) from exc
    return {"revision": version}
