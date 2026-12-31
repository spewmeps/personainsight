"""Admin read models scoped by business ID, tenant and dataset."""

import json
import os
from collections import defaultdict
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta
from itertools import batched, groupby
from types import SimpleNamespace
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError

from personainsight.api import mcp_monitor
from personainsight.core.config import ACCOUNTS, TZ, digest, encode, timestamp
from personainsight.engine.compute import snapshot_version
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
    source_metadata,
    source_query,
    source_sql,
)
from personainsight.repositories.database import owner_id, transaction
from personainsight.repositories.local import record_visible
from personainsight.security.identity import require_admin
from personainsight.services.overview import (
    REGISTERED_USERS,
    detail_requested,
    overview_entries,
    registered_args,
    user_totals,
)
from personainsight.services.site import Site
from personainsight.services.user_summary import display_identity, summarize, user_row
from personainsight.workers import policy, policy_store

router = APIRouter(prefix="/site/console", dependencies=[Depends(require_admin)])
router.include_router(mcp_monitor.router)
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


def visible_identity(raw, blocked, revoked, *, department=False):
    identity = json.loads(raw or "{}")
    if identity.get("article_id") in json.loads(revoked or "[]"):
        return {}
    if block_filter(json.loads(blocked or "[]"))(encode(identity)):
        return {}
    result = display_identity(identity)
    if department and isinstance(identity.get("department"), str):
        result["department"] = identity["department"].strip()
    return result


@router.get("/account-search")
def account_search(
    uid: Annotated[str, Query(max_length=64)] = "",
    q: Annotated[str, Query(max_length=128)] = "",
):
    """Resolve one selected account or search a bounded set of extended identities."""
    uid, q = uid.strip(), q.strip()
    if not uid and not q:
        return {"accounts": []}
    tenant = os.getenv("MEM0_TENANT", "demo")
    scope = digest([tenant, "extended", None])
    aliases = {value: name for name, value in ACCOUNTS.items()}
    prefix = scope + ":"
    if uid:
        where = "i.owner_id = %s"
        args = [owner_id(scope, ACCOUNTS.get(uid, uid))]
    else:
        where = """i.owner_id LIKE %s AND (
            i.owner_id = %s OR strpos(lower(r.body::json->>'name'),lower(%s))>0
            OR strpos(lower(r.body::json->>'w3id'),lower(%s))>0)"""
        args = [prefix + "%", owner_id(scope, q), q, q]
    registered = "k.owner_id IS NOT NULL"
    if aliases:
        registered += " OR i.owner_id IN %s"
        args.append(tuple(owner_id(scope, a) for a in aliases))
    args.append(owner_id(scope, q))
    with transaction() as cur:
        cur.execute(
            f"""SELECT i.owner_id,i.value,r.body,b.value,v.value
                FROM spark_persona_core_sync_user_state i
                LEFT JOIN spark_persona_core_sync_user_state k
                  ON k.owner_id=i.owner_id AND k.key='spark_keys'
                LEFT JOIN spark_persona_core_source_record r
                  ON r.owner_id=i.owner_id AND r.id='profile:P01:v1'
                LEFT JOIN spark_persona_core_sync_user_state b
                  ON b.owner_id=i.owner_id AND b.key='blocked'
                LEFT JOIN spark_persona_core_sync_user_state v
                  ON v.owner_id=i.owner_id AND v.key='revoked'
                WHERE i.key='instance' AND {where} AND ({registered})
                ORDER BY CASE WHEN i.owner_id=%s THEN 0 ELSE 1 END, i.owner_id
                LIMIT 10""",
            tuple(args),
        )
        accounts = []
        for owner, instance, raw, blocked, revoked in cur:
            key = owner[len(prefix) :]
            identity = visible_identity(raw, blocked, revoked)
            if (
                not uid
                and key != q
                and not any(q.casefold() in v.casefold() for v in identity.values())
            ):
                continue
            token = digest([tenant, "extended", key, json.loads(instance)])
            accounts.append(
                {
                    "uid": key,
                    "user": aliases.get(key, key),
                    "dataset": "extended",
                    "subject": f"{key}-extended-{token[:16]}",
                    **identity,
                }
            )
    return {"accounts": accounts}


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
                by_owner[owner].update(visible_identity(raw, blocked, revoked))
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


def current_indexes(cur, now):
    """Check publication versions in bulk, without loading every user's evidence."""
    tenant = os.getenv("MEM0_TENANT", "demo")
    scope = digest([tenant, "extended", None])
    prefix = scope + ":"
    demos = {owner_id(scope, uid): name for name, uid in ACCOUNTS.items()}
    cur.execute(
        """SELECT i.owner_id,i.value,p.value::json->>'version',
                  (p.value::json->'summary_inputs'->'profiles') IS NULL,
                  coalesce((SELECT max(event_no) FROM spark_persona_core_source_change_log l
                            WHERE l.owner_id=i.owner_id),0)
           FROM spark_persona_core_sync_user_state i
           JOIN spark_persona_core_sync_user_state p ON p.owner_id=i.owner_id AND p.key='published'
           WHERE i.key='instance' AND i.owner_id LIKE %s AND p.value<>'null'
             AND (i.owner_id IN %s OR EXISTS (SELECT 1 FROM spark_persona_core_sync_user_state k
                  WHERE k.owner_id=i.owner_id AND k.key='spark_keys'))""",
        (prefix + "%", tuple(demos) or ("",)),
    )
    candidates = cur.fetchall()
    if not candidates:
        return {}
    cur.execute(
        """SELECT owner_id,key,value FROM spark_persona_core_sync_user_state
           WHERE owner_id IN %s AND key IN ('blocked','revoked','withdrawn','clock','spark_articles','sync_clock')""",
        (tuple(row[0] for row in candidates),),
    )
    settings = defaultdict(dict)
    for owner, key, value in cur:
        settings[owner][key] = json.loads(value)
    matches = {}
    for owner, raw, version, legacy, mark in candidates:
        uid = owner[len(prefix) :]
        token = digest([tenant, "extended", uid, json.loads(raw)])
        subject = f"{uid}-extended-{token[:16]}"
        match = (uid, demos.get(owner, uid), "extended", subject)
        state = settings[owner]
        clock = state.get("sync_clock", {})
        if state.get("spark_articles") is None or "mark" not in clock:
            # Fixture accounts and older publications reconstruct their own clock.
            with registered_site(match) as site:
                if site.publication_current(site.get("published")):
                    matches[subject] = match
            continue
        if clock["mark"] != mark:
            continue
        fixed = os.getenv("DEMO_AS_OF") or state.get("clock")
        snapshot = SimpleNamespace(
            subject=subject, articles=state["spark_articles"], get=state.get
        )
        if version == snapshot_version(
            snapshot,
            mark,
            timestamp(fixed) if fixed else now,
            clock.get("edges", {}),
            legacy=legacy,
        ):
            matches[subject] = match
    return matches


def index_totals(now):
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    with transaction() as cur:
        cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        matches = current_indexes(cur, now)
        if not matches:
            return {"total": 0, "today": 0}
        sql, args = index_sql(matches, "", "")
        cur.execute(
            "SELECT count(*),count(CASE WHEN created_at >= %s AND created_at < %s THEN 1 END) FROM ("
            + sql
            + ") indexes",
            [midnight, midnight + timedelta(days=1), *args],
        )
        total, today = cur.fetchone()
    return {"total": total, "today": today}


@router.get("/user-totals")
def totals():
    taxonomy = catalog()
    summary = user_totals(os.getenv("MEM0_TENANT", "demo"))
    return {
        **summary,
        "indexes": index_totals(summary["as_of"]),
        "taxonomy": {
            "sources": len(taxonomy["sources"]),
            "groups": len(taxonomy["groups"]),
            "directions": sum(len(g["directions"]) for g in taxonomy["groups"]),
            "profiles": len(taxonomy["models"]),
        },
    }


@router.get("/user-list")
def user_list(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    scope: Literal["all", "synced", "pending", "failed"] = "all",
    q: Annotated[str, Query(max_length=256)] = "",
    start: date | None = None,
    end: date | None = None,
):
    """List registered users independently of the activity snapshot refresh."""
    if start and end and start > end:
        raise HTTPException(400, "开始日期不能晚于结束日期")
    tenant = os.getenv("MEM0_TENANT", "demo")
    now = datetime.now(TZ)
    term = q.strip().casefold()
    counts = dict.fromkeys(("synced", "pending", "failed"), 0)
    result = []
    filtered = 0
    offset = (page - 1) * page_size
    with transaction() as cur:
        cur.execute(
            """SELECT u.owner_id,u.joined,u.status,u.error_message,u.task_version,
                      r.body,b.value,v.value FROM ("""
            + REGISTERED_USERS
            + """) u
               LEFT JOIN spark_persona_core_source_record r ON r.owner_id=u.owner_id AND r.id='profile:P01:v1'
               LEFT JOIN spark_persona_core_sync_user_state b ON b.owner_id=u.owner_id AND b.key='blocked'
               LEFT JOIN spark_persona_core_sync_user_state v ON v.owner_id=u.owner_id AND v.key='revoked'
               ORDER BY u.joined DESC NULLS LAST,u.owner_id""",
            registered_args(tenant),
        )
        for owner, first, status, error, version, raw, blocked, revoked in cur:
            joined = first.astimezone(TZ) if first and first <= now else None
            if (start and (not joined or joined.date() < start)) or (
                end and (not joined or joined.date() > end)
            ):
                continue
            uid = owner.split(":", 1)[1]
            identity = (
                visible_identity(raw, blocked, revoked, department=True)
                if term
                else None
            )
            if term and term not in " ".join([uid, *identity.values()]).casefold():
                continue
            counts[status] += 1
            if scope != "all" and status != scope:
                continue
            filtered += 1
            if offset < filtered <= offset + page_size:
                result.append(
                    {
                        "uid": uid,
                        "joined": joined,
                        "sync": status,
                        "error": error if status == "failed" else None,
                        "task": version,
                        **(
                            identity
                            if identity is not None
                            else visible_identity(
                                raw, blocked, revoked, department=True
                            )
                        ),
                    }
                )
    return {
        "as_of": now,
        "counts": counts,
        "total": sum(counts.values()),
        "filtered_total": filtered,
        "users": result,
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


def index_sql(subjects, level, semantic):
    score = ""
    args = []
    if semantic:
        memory = get_memory_instance()
        vector = memory.embedding_model.embed(semantic, "search")
        score = f",{memory.vector_store.similarity_sql} AS similarity"
        args.append(memory.vector_store.vector(vector))
    sql = f"""SELECT subject,id,payload->>'knowledge_level' AS kind,payload->>'status' AS state,
        payload->>'data' AS content,(payload->>'created_at')::timestamptz AS created_at,
        (payload->>'updated_at')::timestamptz AS updated_at,
        coalesce(payload->>'occurred_at',payload->>'evidence_end_at')::timestamptz AS event_at,
        payload->>'direction' AS direction,payload{score} FROM {table()} WHERE subject IN %s AND (payload->>'write_key') IS NOT NULL"""
    args.append(tuple(subjects))
    if level:
        sql += " AND payload->>'knowledge_level'=%s"
        args.append(level)
    return sql, args


def source_matches(site, claims, sources):
    docs = site.visible()
    keys = {k for k, r in docs.items() if (category(r) or "基本信息") in sources}
    return tuple(mid for mid, c in claims.items() if keys.intersection(c["refs"]))


def all_sources_sql(cur, now):
    """Apply visibility and lifecycle rules per owner in the list snapshot."""
    tenant = os.getenv("MEM0_TENANT", "demo")
    _, prefix, demos = registered_args(tenant)
    cur.execute(
        """SELECT i.owner_id,s.key,s.value FROM spark_persona_core_sync_user_state i
        LEFT JOIN spark_persona_core_sync_user_state s ON s.owner_id=i.owner_id
          AND s.key IN ('blocked','revoked','clock','spark_articles')
        WHERE i.key='instance' AND i.owner_id LIKE %s AND (i.owner_id IN %s OR EXISTS
          (SELECT 1 FROM spark_persona_core_sync_user_state k
           WHERE k.owner_id=i.owner_id AND k.key='spark_keys'))""",
        (prefix, demos),
    )
    settings = defaultdict(dict)
    for owner, key, value in cur:
        settings[owner][key] = json.loads(value) if key else None
    allowed = {}
    for owners in batched(settings, 16):
        cur.execute(
            """SELECT owner_id,id,body FROM spark_persona_core_source_record
            WHERE owner_id IN %s ORDER BY owner_id,ordinal""",
            (owners,),
        )
        for owner, group in groupby(cur, key=lambda row: row[0]):
            uid = owner.split(":", 1)[1]
            state = settings[owner]
            articles = state.get("spark_articles")
            fixed = os.getenv("DEMO_AS_OF") or state.get("clock")
            clock = timestamp(fixed) if fixed else now
            if articles is None:
                # Demo fixtures have a separate article catalog and replay clock.
                if owner not in demos:
                    continue
                user = next(name for name, value in ACCOUNTS.items() if value == uid)
                site = Site(user, "extended")
                with closing(site.db), closing(site.engine):
                    articles, clock = site.articles, site.now
            revoked = set(state.get("revoked", []))
            docs = {}
            for _, key, body in group:
                doc = json.loads(body)
                if record_visible(uid, articles, revoked, key, doc):
                    docs[key] = doc
            for key, kind, status in source_metadata(
                docs, clock, state.get("blocked", [])
            ):
                allowed[str(len(allowed))] = [kind, status, owner, key]
    return source_query(allowed)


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
        sql, args = index_sql([site.subject], LEVEL.get(view, level), semantic)
        if sources:
            sql += " AND id IN %s"
            args.append(source_matches(site, claims, sources) or ("",))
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
    all_users: bool = False,
    semantic: bool = False,
    threshold: float = Query(0, ge=0, le=1),
):

    if end == date.max:
        end = None
    if (
        (
            all_users
            and (
                view not in (*LEVEL, "memories", "sources")
                or uid
                or item
                or dataset != "extended"
            )
        )
        or view not in VIEWS
        or (start and end and start > end)
        or (level and level not in LEVELS)
    ):
        raise HTTPException(400, "查询条件不正确")
    with transaction() if all_users else account(request, uid, dataset) as context:
        by_score = semantic and keyword.strip() and view in (*LEVEL, "memories")
        query = keyword if by_score else ""
        site = None if all_users else context
        if all_users:
            context.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            claims = None
            if view == "sources":
                sql, args = all_sources_sql(context, datetime.now(TZ))
            else:
                matches = current_indexes(context, datetime.now(TZ))
                if not matches:
                    return {"count": 0, "results": []}
                sql, args = index_sql(matches, LEVEL.get(view, level), query)
                if source:
                    ids = []
                    for match in matches.values():
                        with registered_site(match) as owner:
                            ids.extend(source_matches(owner, published(owner), source))
                    sql += " AND id IN %s"
                    args.append(tuple(ids) or ("",))
        else:
            sql, args, claims = query_data(site, view, level, source, query)
        filters = ["1=1"]
        raw = view in ("sources", "timeline", "archive")
        if (
            clock == "event_at"
            and not (raw or all_users or claims is not None or view == "messages")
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
        tie = ",uid" if all_users and raw else ""
        with transaction() as cur:
            cur.execute("SELECT count(*)" + base, args)
            (count,) = cur.fetchone()
            cur.execute(
                "SELECT *"
                + base
                + f" ORDER BY {order} DESC NULLS LAST,id DESC{tie} LIMIT %s OFFSET %s",
                [*args, limit, offset],
            )
            result = rows(cur)
        if all_users and not raw:
            grouped = defaultdict(list)
            for row in result:
                grouped[row.pop("subject")].append(row)
            for subject, items in grouped.items():
                with registered_site(matches[subject]) as owner:
                    manifest = published(owner)
                    for row in items:
                        verified(row["id"], row["payload"], manifest)
                        row["uid"] = owner.uid
        for row in result:
            if claims is not None or (all_users and not raw):
                row.pop("subject", None)
                p = row.pop("payload")
                if claims is not None:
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
