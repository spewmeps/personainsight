"""Build a single, version-checked view without running inference or sync."""

from collections import defaultdict
from datetime import datetime
from hmac import compare_digest
from hmac import digest as mac

from fastapi import HTTPException

from personainsight.core.config import TZ, encode, timestamp
from personainsight.core.credentials import secret
from personainsight.engine.compute import source
from personainsight.engine.knowledge import restore
from personainsight.engine.lifecycle.policy import deadline, evaluate
from personainsight.engine.profiles import block_filter, enabled
from personainsight.models.insights import Result
from personainsight.models.registry import OBSERVATIONS, PROFILES, SOURCES
from personainsight.services.user_summary import display_identity

LEVELS = {"memories": "memory", "observations": "observation", "profiles": "profile"}
# A panorama-only grant excludes message text, queries, excerpts and arbitrary payload fields.
PUBLIC_FIELDS = {
    "topic",
    "article_id",
    "title_at_event",
    "brand",
    "direction",
    "subfield",
    "department",
    "role",
    "skill",
    "level",
    "team",
    "domain",
    "element",
    "activity_type",
    "action",
    "project",
    "format",
}
NAMES = {"identity": "基本信息", "relation": "主题关注关系"}


def page(rows, limit, cursor, scope):
    def token(offset):
        value = encode(["insights-v1", scope, offset]).encode()
        return f"{offset}." + mac(secret("jwt.key").encode(), value, "sha256").hex()

    start = 0
    if cursor:
        prefix, _, _ = cursor.partition(".")
        if not prefix.isascii() or not prefix.isdecimal() or not cursor.isascii():
            raise HTTPException(422, "INVALID_CURSOR")
        start = int(prefix)
        if not compare_digest(cursor, token(start)) or not 0 < start < len(rows):
            raise HTTPException(409, "INVALID_OR_STALE_CURSOR")
    end = start + limit
    more = end < len(rows)
    return rows[start:end], {
        "limit": limit,
        "has_more": more,
        "next_cursor": token(end) if more else None,
    }


def visible(site, now, keys):
    docs = site.visible(keys)
    states = evaluate(docs, now)
    terms = site.get("blocked", [])
    blocked = block_filter(terms)
    result = {}
    for key, row in docs.items():
        if (
            states[key] == "future"
            or not enabled(row)
            or (terms and blocked(encode(row)))
        ):
            continue
        if (
            key.startswith("chat:")
            or row.get("message_id")
            or source(key, row) == "question"
        ) and (row.get("consent") is not True or row.get("role") != "user"):
            continue
        result[key] = row
    return result, states, blocked


def name(code):
    return SOURCES[code].name if code in SOURCES else NAMES[code]


def records(docs, states):
    rows = []
    for key, body in docs.items():
        code = source(key, body)
        rows.append(
            {
                "id": key,
                "source_code": code,
                "source_name": name(code),
                "state": states[key],
                "occurred_at": timestamp(body["occurred_at"])
                if body.get("occurred_at")
                else None,
                "expires_at": deadline(body),
                "body": body,
            }
        )
    oldest = datetime.min.replace(tzinfo=TZ)
    return sorted(
        rows, key=lambda r: (r["occurred_at"] or oldest, r["id"]), reverse=True
    )


def raw_data(rows, options, scope):
    selected = []
    for row in rows:
        if options.source_codes and row["source_code"] not in options.source_codes:
            continue
        if options.state and row["state"] != options.state:
            continue
        day = row["occurred_at"].date() if row["occurred_at"] else None
        if (
            options.start
            and (not day or day < options.start)
            or options.end
            and (not day or day >= options.end)
        ):
            continue
        selected.append(row)
    filters = options.model_dump(mode="json", exclude={"cursor", "limit"})
    items, pagination = page(
        selected, options.limit, options.cursor, [scope, "raw_data", filters]
    )
    return {
        "status": "ready",
        "total": len(selected),
        "active_count": sum(r["state"] == "active" for r in selected),
        "items": items,
        "pagination": pagination,
    }


def panorama(rows, identity, options, scope, raw_access):
    grouped = defaultdict(list)
    for row in rows:
        code = row["source_code"]
        if (
            row["state"] == "active"
            and code != "identity"
            and (not options.source_codes or code in options.source_codes)
        ):
            grouped[code].append(row)
    if options.cursors.keys() - grouped.keys():
        raise HTTPException(409, "INVALID_OR_STALE_CURSOR")
    groups = []
    deadlines = []
    for code, values in sorted(grouped.items()):
        ttl = SOURCES[code].ttl_days if code in SOURCES else None
        end = min((v["expires_at"] for v in values if v["expires_at"]), default=None)
        if end:
            deadlines.append(end)
        kind = (
            "review"
            if code == "skill"
            else "ttl"
            if ttl
            else "explicit"
            if end
            else "until_changed"
        )
        chunk, pagination = page(
            values, options.limit, options.cursors.get(code), [scope, "panorama", code]
        )
        items = []
        for row in chunk:
            body = row["body"]
            if not raw_access:
                body = {
                    k: v
                    for k, v in body.items()
                    if k in PUBLIC_FIELDS
                    and isinstance(v, (str, int, float, bool))
                    and code != "question"
                }
            items.append(
                {
                    "source_id": row["id"],
                    "value": body,
                    "occurred_at": row["occurred_at"],
                    "expires_at": row["expires_at"],
                }
            )
        groups.append(
            {
                "code": code,
                "name": name(code),
                "active_count": len(values),
                "items": items,
                "pagination": pagination,
                "validity": {"type": kind, "ttl_days": ttl, "next_expiration_at": end},
            }
        )
    return {
        "status": "ready",
        "identity": {
            k: v
            for k, v in identity.items()
            if k in ("name", "department", "role", "verified_role")
            and isinstance(v, str)
        },
        "dimensions": groups,
        "summary": {
            "active_dimensions": len(groups),
            "active_records": sum(map(len, grouped.values())),
            "next_expiration_at": min(deadlines, default=None),
        },
    }


def matches(meta, options):
    return all(
        value is None or meta.get(key) == value
        for key, value in (
            ("observation_group", options.group),
            ("observation_direction", options.direction),
            ("topic", options.topic),
            ("cross_article", options.cross_article),
        )
    ) and (
        meta.get("evidence_count", 0) >= options.min_evidence
        and (
            not options.updated_since
            or timestamp(meta["updated_time"]).date() >= options.updated_since
        )
    )


def present(mid, claim, docs, expand):
    meta = claim["metadata"]
    refs = claim["refs"]
    ids = refs[:20]
    evidence = {"count": len(refs), "source_ids": ids, "has_more": len(refs) > len(ids)}
    if expand:
        evidence["sources"] = {key: docs[key] for key in ids}
    item = {
        "id": mid,
        "text": claim["text"],
        "updated_at": meta["updated_time"],
        "evidence": evidence,
        "evidence_count": len(refs),
    }
    if meta.get("topic"):
        item["topic"] = meta["topic"]
    field = claim["field"]
    if claim["kind"] == "memory":
        item.update(
            type="explicit_interest"
            if field == "interests"
            else "long_term_preference",
            extraction={
                "规则提取": "rule",
                "模型提取": "model",
                "规则与模型提取": "mixed",
            }.get(meta.get("extraction")),
        )
    elif claim["kind"] == "observation":
        item.update(
            group=meta["observation_group"],
            direction=field,
            direction_name=OBSERVATIONS[field].name,
            article_count=meta["article_count"],
            cross_article=meta["cross_article"],
        )
    else:
        item.update(
            profile_type=meta["profile_type"],
            model_key=field,
            name=PROFILES[field].name,
        )
    return item


def claims(site, section, query, publication, docs, blocked, scope):
    entries = publication["memories"]
    options = getattr(query.options, section, None)
    ids = []
    for mid, entry in entries.items():
        if entry["kind"] != LEVELS[section]:
            continue
        meta = entry["metadata"]
        if (
            meta.get("status") != "active"
            or not entry["refs"]
            or not all(k in docs for k in entry["refs"])
        ):
            continue
        if section == "observations" and not matches(meta, options):
            continue
        ids.append(mid)
    ids.sort(
        key=lambda mid: (timestamp(entries[mid]["metadata"]["updated_time"]), mid),
        reverse=True,
    )
    result = {"status": "ready", "total": len(ids), "items": []}
    if options:
        filters = options.model_dump(mode="json", exclude={"cursor", "limit"})
        ids, result["pagination"] = page(
            ids,
            options.limit,
            options.cursor,
            [scope, section, publication.get("as_of"), filters],
        )
    rows = {}
    if ids:
        for row in site.engine.lookup(ids):
            if row["user_id"] != site.subject:
                raise RuntimeError("索引主体不匹配")
            rows[row["id"]] = row
    for mid in ids:
        claim = restore(entries[mid], rows[mid])
        if blocked(claim["text"]):
            raise RuntimeError("blocked claim")
        result["items"].append(present(mid, claim, docs, query.expand_evidence))
    return result


def read_insights(site, query, raw_access, trace):
    version = site.version()
    now = site.now
    scope = [site.subject, version]
    pub = site.get("published")
    current = site.publication_current(pub)
    full_sources = bool({"raw_data", "panorama"}.intersection(query.include))
    keys = None
    if not full_sources:
        # Current publications already account for state replacements. Only load
        # identity and cited sources for the requested levels to recheck access.
        keys = {site.identity_id}
        if current:
            levels = {LEVELS[section] for section in query.include}
            for entry in pub["memories"].values():
                if entry["kind"] in levels:
                    keys.update(entry["refs"])
    docs, states, blocked = visible(site, now, keys)
    identity = (
        docs.get(site.identity_id, {})
        if states.get(site.identity_id) == "active"
        else {}
    )
    user = display_identity(identity)
    if query.w3id and user.get("w3id") != query.w3id:
        raise HTTPException(404, "USER_NOT_FOUND")
    sync = site.sync_status(version)
    data = {}
    if full_sources:
        rows = records(docs, states)
        if "raw_data" in query.include:
            data["raw_data"] = raw_data(rows, query.options.raw_data, scope)
        if "panorama" in query.include:
            data["panorama"] = panorama(
                rows, identity, query.options.panorama, scope, raw_access
            )
    for section in query.include:
        if section not in LEVELS:
            continue
        if not current:
            state = (
                "failed" if sync["state"] == "failed" else "stale" if pub else "pending"
            )
            data[section] = {"status": state, "items": []}
            continue
        try:
            data[section] = claims(site, section, query, pub, docs, blocked, scope)
        except (KeyError, RuntimeError):
            data[section] = {"status": "failed", "items": []}
    if version != site.version() or pub != site.get("published"):
        raise HTTPException(409, "SNAPSHOT_CHANGED")
    return Result(
        request_id=trace,
        status="success"
        if all(s["status"] == "ready" for s in data.values())
        else "partial",
        user=dict(uid=site.uid, **user),
        as_of=now,
        data=data,
        snapshot={
            "version": version,
            "is_current": current,
            "sync_status": sync["state"],
            "published_at": sync.get("completed_at") if current else None,
        },
    )
