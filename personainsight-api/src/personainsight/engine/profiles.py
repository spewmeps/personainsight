"""Derive evidence-backed profiles and observations from eligible facts."""

import os
import re
from collections import defaultdict
from concurrent.futures import wait
from datetime import timedelta

from personainsight.core.config import digest, encode, timestamp
from personainsight.engine.compute import source
from personainsight.engine.facts import document_claim
from personainsight.engine.lifecycle.policy import category, weight
from personainsight.engine.observations import observations
from personainsight.models.registry import BY_NAME, OBSERVATIONS, PROFILES

SUMMARIES = {
    "current_focus": ("task", {"AI助手提问"}),
    "preferences": ("interaction_preference", {"AI助手提问", "分享内容"}),
}
SCOPES = {}
LIMITS = {}
for field, (calc, kinds) in SUMMARIES.items():
    for definition in OBSERVATIONS.values():
        if definition.calculator == calc and definition.enabled:
            SCOPES[field] = (kinds, definition.parameters["prompt"])
            LIMITS[field] = definition.parameters["max_chars"]


def summarize(field, selected, generate):
    kinds, instruction = SCOPES[field]
    keys = [k for k, r in selected.items() if category(r) in kinds]
    if not keys:
        return None
    numbered = {str(i): k for i, k in enumerate(keys, 1)}
    part = generate(
        instruction
        + f"限{LIMITS[field]}字，不输出姓名工号。"
        + '只输出 {"text":"结论","refs":[1,2]}，refs 仅列支撑该结论的输入编号，无依据返回 {"text":"","refs":[]}。',
        {i: selected[k] for i, k in numbered.items()},
    )
    if not part["text"]:
        return None
    if field == "current_focus" and re.search(
        r"已(?:经)?(?:完成|结束|取消|撤销|关闭|验收)|选型完成|决定采用", part["text"]
    ):
        # A completed decision remains searchable as a fact, never an active goal.
        return None
    if not part.get("refs") or any(str(i) not in numbered for i in part["refs"]):
        # An unsupported candidate must not block independently supported models.
        return None
    refs = [numbered[str(i)] for i in part["refs"]]
    if field == "preferences" and len(set(refs)) == 1:
        item = selected[refs[0]]
        if not item.get("long_term_preference") and not re.search(
            "以后|今后|长期|总是|每次|优先|习惯|偏好", item.get("content", "")
        ):
            return None
    return {"text": part["text"][: LIMITS[field]], "refs": refs}


def interests(site, docs, blocked, params=None):
    params = params or OBSERVATIONS["technical_interest"].parameters
    views = defaultdict(list)
    saved = defaultdict(list)
    explicit = {}
    start = site.today - timedelta(days=params["window_days"] - 1)
    for k, r in docs.items():
        if k.startswith("relation:") and r["target"] in site.topics:
            explicit[r["target"]] = k
        if category(r) in ("关注的学术领域", "关注的技术要素"):
            t = r.get("topic") or r.get("subfield")
            if t:
                explicit[t] = k
        if (
            r.get("action") not in ("view", "favorite")
            or timestamp(r["occurred_at"]) < start
        ):
            continue
        for topic in site.articles[r["article_id"]]["topics"]:
            (views if r["action"] == "view" else saved)[topic].append(k)
    result = []
    for topic, k in reversed(list(explicit.items())):
        if not blocked(topic):
            result.append((topic, [k], True))
    inferred = []
    for topic, keys in views.items():
        if blocked(topic) or topic in explicit:
            continue
        if (
            len({timestamp(docs[k]["occurred_at"]).date() for k in keys})
            >= params["min_browse_days"]
            and saved[topic]
        ):
            refs = keys + saved[topic]
            inferred.append(
                (
                    sum(weight(docs[k], site.now) for k in refs),
                    topic,
                    refs,
                )
            )
    return result[:5] + [
        (t, refs, False)
        for _, t, refs in sorted(inferred, reverse=True)[: params["top_k"]]
    ]


def build(
    site,
    docs,
    previous=None,
    *,
    work,
    states,
    cached_facts=None,
    resources,
    priority,
    generate,
):
    terms = site.get("blocked", [])
    blocked = block_filter(terms)
    valid = {
        k: r
        for k, r in docs.items()
        if states[k] == "active" and enabled(r) and not (terms and blocked(encode(r)))
    }
    groups = defaultdict(list)
    for k, r in valid.items():
        groups[category(r) or "基本信息"].append(k)
    selected = {}
    for keys in groups.values():
        for k in sorted(
            keys, key=lambda k: valid[k].get("occurred_at", ""), reverse=True
        )[:8]:
            selected[k] = valid[k]
    # Cache only selected, still valid evidence. A change to one scope does not
    # regenerate unrelated summaries or advance their versions.
    previous = previous or {}
    cache = {}
    parts = {}
    jobs = {}
    limits = resources.limits
    ranks = {"current_focus": limits.focus, "preferences": limits.preferences}
    for field in sorted(SCOPES, key=ranks.get):
        if not any(
            OBSERVATIONS[k].calculator == SUMMARIES[field][0] for k in work.targets
        ):
            cache[field] = previous.get("summary_inputs", {}).get(
                field, {"token": None, "part": None}
            )
            continue
        kinds, instruction = SCOPES[field]
        inputs = {
            k: r
            for k, r in selected.items()
            if category(r) in kinds
            and not (field == "current_focus" and r.get("long_term_preference"))
        }
        token = digest(
            [instruction, inputs, os.getenv("LLM_MODEL"), terms, LIMITS[field]]
        )
        old = previous.get("summary_inputs", {}).get(field, {})
        cache[field] = {"token": token, "part": None}
        legacy = digest([instruction, inputs, os.getenv("LLM_MODEL"), terms])
        if token == old.get("token") or (
            "config" not in previous
            and old.get("token") == legacy
            and LIMITS[field] == {"current_focus": 160, "preferences": 150}[field]
        ):
            cache[field]["part"] = old["part"]
        elif inputs:
            jobs[field] = resources.llm.submit(
                priority * 100 + ranks[field], summarize, field, inputs, generate
            )
    try:
        for field, future in jobs.items():
            cache[field]["part"] = future.result()
    finally:
        for future in jobs.values():
            future.cancel()
        wait(jobs.values())
    for field in SCOPES:
        part = cache[field]["part"]
        if part and not blocked(part["text"]):
            parts[field] = part
        else:
            cache[field]["part"] = None

    topic_work = work.topic_work
    topics = interests(site, valid, blocked) if topic_work else []
    review_history = {
        k: r
        for k, r in docs.items()
        if states[k] == "superseded"
        and enabled(r)
        and category(r) == "擅长领域"
        and r.get("reviewer")
        and r.get("evidence")
        and not (terms and blocked(encode(r)))
    }
    claims = []
    results = {}
    for rule in OBSERVATIONS.values():
        if not rule.enabled or rule.code not in work.needed:
            continue
        token = None
        if rule.code in work.targets:
            evidence = {k: r for k, r in valid.items() if source(k, r) in rule.sources}
            history = review_history if rule.calculator == "growth" else {}
            extra = None
            if rule.calculator == "technical_interest":
                extra = topics
            elif rule.calculator == "evolution":
                extra = [site.now.date().isoformat(), site.articles]
            elif rule.calculator == "active_days":
                extra = site.now.date().isoformat()
            elif rule.calculator in ("task", "interaction_preference"):
                extra = parts.get(
                    "current_focus" if rule.calculator == "task" else "preferences"
                )
            token = digest([rule.model_dump(), evidence, history, extra, terms])
        values = work.cached("observation", rule, token)
        if values is None:
            if token is None:
                raise RuntimeError("观察状态不完整，需完整对账")
            values = observations(
                site, evidence, topics, parts, history, blocked, rule=rule
            )
            work.record("observation", rule, token, values)
        results[rule.code] = values
        claims.extend(values)

    if topic_work:
        claims.extend(
            {
                "kind": "memory",
                "field": "interests",
                "topic": t,
                "text": "用户明确关注" + t,
                "refs": refs,
            }
            for t, refs, explicit in topics
            if explicit
        )
    else:
        claims.extend(work.reused["memory", "interests"])

    for model in PROFILES.values():
        if not model.enabled or model.code not in work.models:
            continue
        pieces = []
        if model.generator == "identity" and (identity := valid.get(site.identity_id)):
            title = "、".join(
                str(identity[k])
                for k in ("name", "department", "role", "verified_role")
                if identity.get(k)
            )
            pieces.append((f"{title}（工号 {site.uid}）。", [site.identity_id]))
        if model.generator == "interests":
            for explicit, label in [
                (True, "明确关注"),
                (False, "近期阅读和收藏显示，可能关注"),
            ]:
                signals = [(t, refs) for t, refs, flag in topics if flag == explicit]
                if signals:
                    pieces.append(
                        (
                            label + "、".join(t for t, _ in signals) + "。",
                            [k for _, refs in signals for k in refs],
                        )
                    )
        for code in model.observations:
            pieces.extend(
                (c["text"], sorted(set(c["refs"]))) for c in results.get(code, [])
            )
        token = digest([model.model_dump(), pieces, terms])
        values = work.cached("profile", model, token)
        if values is None:
            text = ""
            refs = []
            for piece, keys in pieces:
                if not piece or blocked(piece):
                    continue
                combined = (text + " " + piece).strip()
                if len(combined) > model.max_chars and text:
                    continue
                text = combined[: model.max_chars]
                refs.extend(keys)
            values = (
                [{"kind": "profile", "field": model.code, "text": text, "refs": refs}]
                if text
                else []
            )
            work.record("profile", model, token, values)
        claims.extend(values)
    # The eight-record sample is only for generating summaries. Index history independently.
    carried = {c["refs"][0] for c in work.carry.values()}
    for key, row in docs.items():
        if key in carried or not enabled(row):
            continue
        if states[key] == "future" or (terms and blocked(encode(row))):
            continue
        prior = (cached_facts or {}).get(key)
        if prior and prior["document"]["status"] == states[key]:
            claims.append(prior)
        else:
            claims.append(document_claim(key, row, states[key]))
    return cache, claims


def enabled(row):
    definition = BY_NAME.get(category(row))
    return not definition or definition.enabled


def block_filter(terms):
    needles = tuple(t.casefold() for t in terms)

    def blocked(text):
        value = text.casefold()
        return any(t in value for t in needles)

    return blocked
