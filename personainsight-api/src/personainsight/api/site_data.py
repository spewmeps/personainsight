"""Authenticated source catalog, counts and paged evidence for the Dashboard."""

from collections import Counter
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from personainsight.core.config import DEFAULT_USER, encode, timestamp
from personainsight.engine.lifecycle.policy import category, deadline, evaluate
from personainsight.engine.observations import CATEGORIES, catalog, catalog_name
from personainsight.engine.profiles import block_filter
from personainsight.security.identity import require_admin
from personainsight.services.site import Site
from personainsight.services.user_summary import BEHAVIORS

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


def focus_samples(docs, states):
    """Show only active, explicit website follows, never inferred or chat content."""
    fields = {
        "关注的学术领域": "subfield",
        "订阅品牌/技术方向": "brand",
    }
    samples = {}
    follows = (
        row
        for key, row in docs.items()
        if states[key] == "active" and category(row) in fields
    )
    for row in sorted(follows, key=lambda r: r.get("occurred_at") or "", reverse=True):
        kind = category(row)
        value = row.get(fields[kind]) or row.get("topic")
        if isinstance(value, str) and value.strip():
            labels = samples.setdefault(kind, [])
            if len(labels) < 6 and value.strip() not in labels:
                labels.append(value.strip())
    return samples


def recent_activity(docs, states):
    entries = []
    for key, row in docs.items():
        kind = catalog_name(category(row))
        if (
            kind not in BEHAVIORS
            or states[key] != "active"
            or not row.get("occurred_at")
        ):
            continue
        if kind == "AI助手提问" and (
            row.get("consent") is not True or row.get("role") != "user"
        ):
            continue
        fields = (
            "activity",
            "title_at_event",
            "post_title",
            "title",
            "query",
            "content",
            "topic",
        )
        title = next(
            (
                row[k].strip()
                for k in fields
                if isinstance(row.get(k), str) and row[k].strip()
            ),
            "",
        )
        if title:
            entries.append(
                {
                    "id": key,
                    "kind": kind,
                    "title": title[:120],
                    "at": timestamp(row["occurred_at"]),
                }
            )
    return sorted(entries, key=lambda item: item["at"], reverse=True)[:5]


@router.get("/sources", dependencies=[Depends(require_admin)])
def sources(
    request: Request,
    dataset: Literal["baseline", "extended"] = "extended",
    user: str = DEFAULT_USER,
    source: str | None = None,
    status_only: bool = False,
    preview_focus: bool = False,
    person_view: bool = False,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    if source is not None and (source not in CATEGORIES or not catalog_name(source)):
        raise HTTPException(400, "未知来源")
    source = catalog_name(source)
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
            kind = catalog_name(category(r))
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
        if preview_focus and source is None:
            data["focus_samples"] = focus_samples(docs, states)
        if person_view and source is None:
            identity = docs.get(site.identity_id, {})
            data["identity"] = (
                {
                    k: identity[k]
                    for k in ("department", "role", "verified_role")
                    if isinstance(identity.get(k), str)
                }
                if not blocked(encode(identity))
                else {}
            )
            data["recent"] = recent_activity(docs, states)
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
            if person_view:
                data["fact_count"] = totals["fact"]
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
