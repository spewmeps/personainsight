"""Business taxonomy shared by the publisher, retrieval and Dashboard."""

from datetime import UTC, datetime

from personainsight.core.config import digest, timestamp
from personainsight.engine.lifecycle.policy import category
from personainsight.models.registry import PROFILE_TYPES, SOURCES

LEVELS = ("fact", "memory", "observation", "profile")


def metadata(claim):
    return {
        **claim["metadata"],
        "kind": claim["kind"],
        "direction": claim["field"],
        "write_key": digest(claim),
    }


def fingerprint(claim):
    return digest({k: v for k, v in claim.items() if k != "metadata"})


def manifest_entry(claim):
    return {
        **{k: v for k, v in claim.items() if k not in ("text", "document")},
        "fingerprint": fingerprint(claim),
        "write_key": digest(claim),
    }


def restore(entry, row):
    """Only accept content matching the published ID, text, metadata and evidence."""
    if "fingerprint" not in entry:
        claim = entry
    else:
        claim = {
            k: v for k, v in entry.items() if k not in ("fingerprint", "write_key")
        }
        claim["text"] = row["memory"]
        if claim["kind"] == "fact":
            claim["document"] = {
                k: v
                for k, v in claim["metadata"].items()
                if k
                not in {
                    "knowledge_level",
                    "source",
                    "evidence_ref",
                    "evidence_count",
                    "version",
                    "updated_time",
                }
            }
        if digest(claim) != entry["write_key"]:
            raise RuntimeError("记忆内容不符合发布版本")
    if (
        row["memory"] != claim["text"]
        or not metadata(claim).items() <= (row.get("metadata") or {}).items()
    ):
        raise RuntimeError("记忆元数据不符合发布版本")
    return claim


def annotate(site, claims, previous, docs):
    # Revision counters survive deletions, but contain no withdrawn text or refs.
    revisions = site.get("profile_revisions", {})
    previous = previous or {}
    old = {
        (c.get("fingerprint") or fingerprint(c)): c
        for c in previous.get("memories", {}).values()
        if "metadata" in c
    }
    now = datetime.now(UTC).isoformat()
    seen = set()
    for claim in claims:
        claim["refs"] = sorted(set(claim["refs"]))
        level = claim["kind"]
        refs = claim["refs"]
        if level not in LEVELS or not refs:
            raise ValueError("无效层级或缺少证据")
        sources = {"chat" if r.startswith("chat:") else "website" for r in refs}
        meta = {
            "knowledge_level": level,
            "status": "active",
            "source": next(iter(sources)) if len(sources) == 1 else "multi_source",
            "evidence_ref": digest([site.subject, refs]),
            "evidence_count": len(refs),
            "version": 1,
            "updated_time": now,
        }
        if level == "fact":
            meta.update(claim["document"])
        if claim.get("topic"):
            meta["topic"] = claim["topic"]
        if level == "observation":
            if expert := claim.get("expertise"):
                meta.update(
                    domain=expert["domain"],
                    expert_assessment=expert["expert_assessment"],
                    assessment_type=expert["assessment_type"],
                    verified_roles="、".join(expert["verified_roles"]),
                    evidence_strength=expert["evidence_strength"],
                    technical_elements="、".join(expert["technical_elements"]),
                )
            meta.update(
                observation_group=claim["group"],
                observation_direction=claim["field"],
                article_count=claim["article_count"],
                cross_article=claim["article_count"] >= 2,
            )
        if level == "profile":
            meta["model_key"] = claim["field"]
            typ = PROFILE_TYPES[claim["field"]]
            if typ in seen:
                raise ValueError("画像类型重复")
            seen.add(typ)
            meta["profile_type"] = typ
            meta["version"] = revisions.get(typ, 0) + 1
        prior = old.get(digest(claim))
        if prior and (level != "profile" or prior["metadata"]["profile_type"] == typ):
            meta = prior["metadata"].copy()
        if level == "memory":
            names = {
                "主题关注关系"
                if k.startswith("relation:")
                else (
                    SOURCES[docs[k]["source_code"]].name
                    if docs[k].get("source_code") in SOURCES
                    else category(docs[k])
                )
                for k in refs
            }
            meta["memory_sources"] = "、".join(sorted(filter(None, names)))
            model = "AI助手提问" in names
            meta["extraction"] = (
                "规则与模型提取"
                if model and len(names) > 1
                else "模型提取"
                if model
                else "规则提取"
            )
        if level != "fact":
            dates = [
                timestamp(docs[k]["occurred_at"])
                for k in refs
                if docs[k].get("occurred_at")
            ]
            if dates:
                meta.update(
                    evidence_start_at=min(dates).isoformat(),
                    evidence_end_at=max(dates).isoformat(),
                    evidence_end_day=int(max(dates).strftime("%Y%m%d")),
                )
        claim["metadata"] = meta
        if level == "profile":
            revisions[typ] = claim["metadata"]["version"]
    return revisions


def verified_claims(publication, rows, level, docs):
    expected = {
        mid: c for mid, c in publication["memories"].items() if c["kind"] == level
    }
    result = {}
    for row in rows:
        mid = row["id"]
        if mid not in expected:
            continue
        claim = restore(expected[mid], row)
        if not set(claim["refs"]) <= docs.keys():
            raise RuntimeError("记忆与已发布证据不一致")
        result[mid] = claim
    if result.keys() != expected.keys():
        raise RuntimeError("发布的记忆不完整")
    return result


def profile_fields(claims):
    return {c["field"]: {"text": c["text"], "refs": c["refs"]} for c in claims.values()}
