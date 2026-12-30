"""Admin read models scoped by business ID, tenant and dataset."""

import json
import os
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from personainsight.core.config import ACCOUNTS, TZ, digest, encode
from personainsight.engine.knowledge import LEVELS, restore
from personainsight.engine.lifecycle.policy import category, deadline
from personainsight.engine.observations import CATEGORIES, catalog
from personainsight.engine.profiles import block_filter
from personainsight.providers.memory.mem0.runtime import get_memory_instance
from personainsight.repositories.console import (
    OPERATIONS,
    conversation_sql,
    conversations,
    generation_tasks,
    rows,
    source_sql,
)
from personainsight.repositories.database import owner_id, transaction
from personainsight.security.identity import require_admin
from personainsight.services.overview import (
    detail_requested,
    overview_entries,
    user_totals,
)
from personainsight.services.site import Site
from personainsight.services.user_summary import display_identity, summarize, user_row
from personainsight.workers import policy, policy_store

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
            "SELECT owner_id FROM spark_persona_core_sync_user_state WHERE key='spark_keys' AND owner_id LIKE %s",
            (prefix + "%",),
        )
        for (key,) in cur:
            uid = key[len(prefix) :]
            records.setdefault(key, (uid, uid, "extended"))
        if not records:
            return
        cur.execute(
            "SELECT owner_id,value FROM spark_persona_core_sync_user_state WHERE key='instance' AND owner_id IN %s",
            (tuple(records),),
        )
        for owner, raw in cur.fetchall():
            uid, user, data = records[owner]
            scope = digest([tenant, data, uid, json.loads(raw)])
            yield uid, user, data, f"{uid}-{data}-{scope[:16]}"


@router.get("/options")
def options():
    accounts = [
        {"uid": uid, "user": user, "dataset": data, "subject": subject}
        for uid, user, data, subject in registry()
    ]
    scope = digest([os.getenv("MEM0_TENANT", "demo"), "extended", None])
    by_owner = {
        owner_id(scope, a["uid"]): a for a in accounts if a["dataset"] == "extended"
    }
    # Load only registered users' identities, without scanning their activity history.
    if by_owner:
        with transaction() as cur:
            cur.execute(
                """SELECT r.owner_id, r.body, b.value, v.value
                FROM spark_persona_core_source_record r
                LEFT JOIN spark_persona_core_sync_user_state b
                  ON b.owner_id=r.owner_id AND b.key='blocked'
                LEFT JOIN spark_persona_core_sync_user_state v
                  ON v.owner_id=r.owner_id AND v.key='revoked'
                WHERE r.id='profile:P01:v1' AND r.owner_id IN %s""",
                (tuple(by_owner),),
            )
            for owner, raw, blocked, revoked in cur:
                identity = json.loads(raw)
                if identity.get("article_id") in json.loads(revoked or "[]"):
                    continue
                if block_filter(json.loads(blocked or "[]"))(encode(identity)):
                    continue
                by_owner[owner].update(display_identity(identity))
    return {"accounts": accounts, "sources": list(CATEGORIES) + ["基本信息"]}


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


def table():
    return get_memory_instance().vector_store.collection_name


def verified(mid, payload, claims):
    try:
        return restore(claims[mid], {"memory": payload["data"], "metadata": payload})
    except (KeyError, RuntimeError):
        raise HTTPException(409, "索引与发布清单不一致，请先对账") from None


def demo_row(match, now):
    with registered_site(match) as site:
        return user_row(site, now)


@router.get("/user-totals")
def totals():
    taxonomy = catalog()
    return {
        **user_totals(os.getenv("MEM0_TENANT", "demo")),
        "taxonomy": {
            "sources": len(taxonomy["sources"]),
            "groups": len(taxonomy["groups"]),
            "directions": sum(len(g["directions"]) for g in taxonomy["groups"]),
            "profiles": len(taxonomy["models"]),
        },
    }


@router.get("/users")
def users(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    scope: Literal["all", "active", "added", "synced", "pending", "failed"] = "all",
    q: Annotated[str, Query(max_length=256)] = "",
):
    entries, now, missing, invalid = overview_entries(
        os.getenv("MEM0_TENANT", "demo"), demo_row
    )
    summary = summarize(entries, now, scope=scope, q=q, page=page, page_size=page_size)
    if invalid:
        summary["invalid"] = invalid
    if missing:
        detail_requested.set()
        return JSONResponse(
            jsonable_encoder(
                {
                    "status": "loading",
                    "ready": len(entries),
                    "total": len(entries) + missing + invalid,
                    "preview": summary if entries else None,
                }
            ),
            status_code=202,
            headers={"Retry-After": "3"},
        )
    return summary


@router.get("/overview")
def overview(request: Request, uid: str, dataset: Dataset = "extended"):
    with account(request, uid, dataset) as site:
        version = site.version()
        status = site.sync_status(version)
        docs = site.visible()
        pub = site.get("published") or {}
        counts = {k: 0 for k in LEVELS}
        profiles = []
        current = site.publication_current(pub)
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


def query_data(site, view, level, sources, semantic=""):
    claims = None
    if view == "messages":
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
            score = f",{memory.vector_store.similarity_sql} AS similarity"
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
                "SELECT event,created_at,updated_at FROM spark_persona_core_memory_history WHERE memory_id=%s ORDER BY ordinal DESC LIMIT 100",
                (mid,),
            )
        )
        keys = set(refs)
    else:
        item["deadline"] = deadline(docs[mid])
        item["changes"] = rows(
            site.execute(
                "SELECT operation,source_version,created_at,confirmed_at FROM spark_persona_core_source_change_log WHERE owner_id=%s AND source_id=%s ORDER BY event_no DESC LIMIT 100",
                (site.owner, mid),
            )
        )
        keys = {mid}
        pub = site.get("published") or {}
        claims = pub.get("memories", {}) if site.publication_current(pub) else {}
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

    if end == date.max:
        end = None
    if (
        view not in VIEWS
        or (start and end and start > end)
        or (level and level not in LEVELS)
    ):
        raise HTTPException(400, "查询条件不正确")
    with account(request, uid, dataset) as site:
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
            and view in ("pending", "audits", "messages")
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
                + (",version" if view == "audits" else "")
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
            cur.execute("SELECT count(*)" + base, args)
            (count,) = cur.fetchone()
            cur.execute(
                "SELECT *"
                + base
                + f" ORDER BY {order} DESC NULLS LAST,id DESC LIMIT %s OFFSET %s",
                [*args, limit, offset],
            )
            result = rows(cur)
        for row in result:
            if claims is not None:
                p = row.pop("payload")
                verified(row["id"], p, claims)
                if view == "notes" and p.get("memory_sources"):
                    row["memory_sources"] = p["memory_sources"]
                    row["extraction"] = p.get("extraction")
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
        return {"count": count, "results": result}


@router.get("/generation-tasks")
def user_generation_tasks(
    uid: Annotated[str, Query(pattern=r"^\d{1,20}$")],
    section: Literal["summary", "pending", "processed"] = "summary",
    offset: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=50),
):
    tenant = os.getenv("MEM0_TENANT", "demo")
    owner = owner_id(digest([tenant, "extended", None]), uid)
    with transaction() as cur:
        return generation_tasks(cur, tenant, owner, uid, section, offset, limit)


@router.get("/profile-active")
def profile_active():
    from personainsight.workers.backlog import active_users

    return active_users(os.getenv("MEM0_TENANT", "demo"))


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
    source_kind: Literal["scan", "dispatch", "forecast", "checkpoint"] | None = None,
):
    """Tenant-scoped execution history and live backlog. Unix times are seconds."""
    from personainsight.workers.backlog import history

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
        source_kind,
    )


@router.get("/profile-summary")
def profile_summary(days: int = Query(7, ge=1, le=90)):
    from personainsight.workers.monitor import summary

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
    actor = admin.email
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
