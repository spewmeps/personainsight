"""Authenticated source catalog, counts and paged evidence for the Dashboard."""

from collections import Counter
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from personainsight.core.config import DEFAULT_USER, encode, timestamp
from personainsight.engine.lifecycle.policy import category, deadline, evaluate
from personainsight.engine.observations import CATEGORIES, catalog
from personainsight.engine.profiles import block_filter
from personainsight.security.identity import require_admin
from personainsight.services.site import Site

router = APIRouter(prefix="/site", tags=["site"])


def sync_info(site, version):
    status = site.sync_status(version)
    # A manual verification can succeed without rewriting the publication or task.
    row = site.execute(
        """SELECT finished_at,state FROM spark_persona_core_schedule_execution
           WHERE tenant_id=%s AND user_id=%s AND owner_id=%s AND version=%s
             AND state IN ('succeeded','partial') AND finished_at IS NOT NULL
           ORDER BY id DESC LIMIT 1""",
        (site.tenant, site.uid, site.owner, version),
    ).fetchone()
    if row:
        finished = datetime.fromtimestamp(row[0], UTC)
        if not status["completed_at"] or finished >= status["completed_at"]:
            status["completed_at"] = finished
            status["partial"] = row[1] == "partial"
    return status


def last_updates(site, published):
    # Basic profile data is listed separately from the website records.
    (source_time,) = site.execute(
        """SELECT max(created_at) FROM spark_persona_core_source_change_log
           WHERE owner_id=%s AND source_id<>%s""",
        (site.owner, site.identity_id),
    ).fetchone()
    updates = dict.fromkeys(("memory", "observation", "profile"))
    for claim in (published or {}).get("memories", {}).values():
        level = claim["kind"]
        if level not in updates:
            continue
        value = claim.get("metadata", {}).get("updated_time")
        if value:
            changed = timestamp(value)
            if updates[level] is None or changed > updates[level]:
                updates[level] = changed
    return {"source": source_time, **updates}


@router.get("/sources", dependencies=[Depends(require_admin)])
def sources(
    request: Request,
    dataset: Literal["baseline", "extended"] = "extended",
    user: str = DEFAULT_USER,
    source: str | None = None,
    status_only: bool = False,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    if source is not None and source not in CATEGORIES:
        raise HTTPException(400, "未知来源")
    from personainsight.core.config import valid_subject

    if not valid_subject(user, dataset):
        raise HTTPException(400, "无效用户或数据集")
    site = Site(user, dataset)
    try:
        request.state.site_subject = site.subject
        version = site.version()
        if status_only:
            return {
                "subject": site.subject,
                "version": version,
                "sync": sync_info(site, version),
            }
        docs = site.visible()
        states = evaluate(docs, site.now)
        terms = site.get("blocked", [])
        blocked = block_filter(terms)
        counts = Counter()
        active = Counter()
        keys = []
        for k, r in docs.items():
            kind = category(r)
            if kind not in CATEGORIES:
                continue
            counts[kind] += 1
            if states[k] == "active" and terms and blocked(encode(r)):
                states[k] = "blocked"
            if states[k] == "active":
                active[kind] += 1
            if kind == source:
                keys.append(k)
        data = catalog()
        for item in data["sources"]:
            kind = item["name"]
            item.update(count=counts[kind], active=active[kind])
        keys.sort(key=lambda k: docs[k].get("occurred_at", ""), reverse=True)
        records = [
            {
                "id": k,
                "state": states[k],
                "deadline": deadline(docs[k]),
                "body": docs[k],
            }
            for k in keys[offset : offset + limit]
        ]
        published = site.get("published")
        updates = last_updates(site, published) if source is None else None
        if version != site.version():
            raise HTTPException(409, "数据已变更，请刷新")
        if (
            published
            and published["version"] != version
            and site.publication_current(published)
        ):
            version = published["version"]
        published_counts = None
        if source is None and published and published["version"] == version:
            totals = Counter(c["kind"] for c in published["memories"].values())
            published_counts = {
                level: totals[level] for level in ("memory", "observation", "profile")
            }
        return {
            **data,
            "published_counts": published_counts,
            "subject": site.subject,
            "sync": sync_info(site, version)
            if source is None
            else site.sync_status(version),
            "version": version,
            "as_of": site.now,
            "updated_at": updates,
            "count": sum(counts.values()),
            "active": sum(active.values()),
            "records": records,
            "total": len(keys),
        }
    finally:
        site.engine.close()
        site.db.close()
