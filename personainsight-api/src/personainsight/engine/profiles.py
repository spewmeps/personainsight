"""Derive evidence-backed profiles and observations from eligible facts."""

import os
import re
from collections import defaultdict
from datetime import timedelta

from personainsight.core.config import digest, encode, timestamp
from personainsight.engine.compute import source
from personainsight.engine.facts import document_claim
from personainsight.engine.lifecycle.policy import category, weight
from personainsight.engine.observations import observations
from personainsight.models.registry import BY_NAME, OBSERVATIONS, PROFILES
from personainsight.providers.langfuse import Generation
from personainsight.providers.llm import ModelOutputError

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


PREFERENCE = re.compile("以后|今后|长期|总是|每次|优先|习惯|偏好")
COMPLETED = re.compile("已(?:经)?(?:完成|结束|取消|撤销|关闭|验收)|选型完成|决定采用")


def explicit_preference(row):
    return row.get("long_term_preference") or PREFERENCE.search(
        row.get("content") or ""
    )


def check_output(result, fields, require_memories):
    if not isinstance(result, dict):
        raise ModelOutputError("模型未返回 JSON 对象")
    for field in fields:
        if field not in result:
            raise ModelOutputError(f"模型缺少字段 {field}")
        part = result[field]
        if not isinstance(part, dict):
            raise ModelOutputError(
                f"模型字段 {field} 应为对象，收到 {type(part).__name__}"
            )
        if not isinstance(part.get("text"), str) or not isinstance(
            part.get("refs"), list
        ):
            raise ModelOutputError(f"模型字段 {field} 缺少有效的 text 或 refs")
    if require_memories and not isinstance(result.get("memories"), list):
        raise ModelOutputError("模型未返回 memories 数组")


def validated(field, part, numbered, limit, blocked):
    text = part.get("text")
    refs = part.get("refs")
    if (
        not text.strip()
        or blocked(text)
        or not refs
        or any(str(ref) not in numbered for ref in refs)
        or (field == "current_focus" and COMPLETED.search(text))
    ):
        return None
    return {
        "text": text.strip()[:limit],
        "refs": list(dict.fromkeys(numbered[str(ref)] for ref in refs)),
    }


def memory_candidate(row):
    text = (row.get("content") or "").strip()
    return (
        category(row) == "AI助手提问"
        and row.get("role") == "user"
        and row.get("consent") is True
        and explicit_preference(row)
        and 0 < len(text) <= LIMITS["preferences"]
    )


def extract(jobs, cache, blocked, request):
    rows = {key: row for inputs in jobs.values() for key, row in inputs.items()}
    numbered = {str(index): key for index, key in enumerate(rows, 1)}
    tasks = {}
    allowed = {}
    for field, inputs in jobs.items():
        allowed[field] = {
            index: key for index, key in numbered.items() if key in inputs
        }
        tasks[field] = {
            "rule": SCOPES[field][1],
            "max_chars": LIMITS[field],
            "allowed_refs": list(allowed[field]),
        }
    candidates = {
        index: key
        for index, key in allowed.get("preferences", {}).items()
        if memory_candidate(rows[key])
    }
    result = request(
        jobs,
        '按 tasks 分别归纳观察。每个任务以字段名为键，值为 {"text":"结论","refs":[1]}，'
        "只能引用该任务允许的编号。无依据返回空文本和空数组。不输出姓名工号。"
        '若有 preferences 任务，必须在顶层另返回 "memories":[]，'
        "数组元素仅可为 memory_candidates 中明确表达长期偏好的用户消息编号，"
        "只选仍有效且不冲突的原话，排除临时请求、推测和转述。",
        {
            "tasks": tasks,
            "memory_candidates": list(candidates),
            "records": {index: rows[key] for index, key in numbered.items()},
        },
    )
    for field, inputs in jobs.items():
        part = validated(
            field, result.get(field), allowed[field], LIMITS[field], blocked
        )
        if field == "preferences":
            if (
                part
                and len(part["refs"]) == 1
                and not explicit_preference(inputs[part["refs"][0]])
            ):
                part = None
            ids = result.get("memories") if candidates else []
            memories = {}
            for index in ids:
                key = candidates.get(str(index))
                if key is None:
                    continue
                row = inputs[key]
                text = (row.get("content") or "").strip()
                if not blocked(text):
                    memories.setdefault(text, set()).add(key)
            cache[field]["memories"] = [
                {"text": text, "refs": sorted(memories[text])}
                for text in sorted(memories)
            ]
        cache[field]["part"] = part


def synthesize(jobs, cache, previous, blocked, request):
    tasks = {}
    for field, pieces in jobs.items():
        model = PROFILES[field]
        tasks[field] = {
            "rule": model.rule,
            "max_chars": model.max_chars,
            "evidence": {str(index): text for index, (text, _) in enumerate(pieces, 1)},
        }
        old = previous.get(field, {})
        entry = cache[field]
        if (
            old.get("part")
            and old.get("policy") == entry["policy"]
            and set(old["evidence"]).issubset(entry["evidence"])
            and not blocked(old["part"]["text"])
        ):
            tasks[field]["previous"] = old["part"]["text"]
    result = request(
        jobs,
        "综合有效记忆和观察，按各字段的规则和字数生成画像。区分明确表达与行为推测，"
        "保留否定、例外和未决状态，不新增事实或输出姓名工号。"
        "previous 仅供措辞参考，不作证据。冲突时以最新明确表达为准。"
        '以字段名为键，值为 {"text":"画像","refs":[1]}，仅引用本字段 evidence 编号。'
        "无依据返回空文本和空数组。",
        tasks,
    )
    for field, pieces in jobs.items():
        part = validated(
            field,
            result.get(field),
            {str(index): index - 1 for index in range(1, len(pieces) + 1)},
            PROFILES[field].max_chars,
            blocked,
        )
        if part:
            part["refs"] = sorted(
                {key for index in part["refs"] for key in pieces[index][1]}
            )
        cache[field]["part"] = part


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
    report=None,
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
        keys.sort(
            key=lambda key: (valid[key].get("occurred_at", ""), key), reverse=True
        )
        for key in keys[:8]:
            selected[key] = valid[key]
    preferences = [
        key for key in groups["AI助手提问"] if explicit_preference(valid[key])
    ][:8]
    # Cache only selected, still valid evidence. A change to one scope does not
    # regenerate unrelated summaries or advance their versions.
    old = (previous or {}).get("summary_inputs", {})
    cache = {}
    parts = {}
    jobs = {}
    limits = resources.limits
    ranks = {"current_focus": limits.focus, "preferences": limits.preferences}

    def request(fields, instruction, payload):
        rank = min(ranks[field] for field in fields)
        template = {field: {"text": "", "refs": []} for field in fields}
        if "tasks" in payload and "preferences" in fields:
            template["memories"] = []
        instruction += (
            " 严格按以下顶层结构返回，所有键必须保留，无依据时保留空值："
            + encode(template)
        )

        # Resubmit through the same meter so correction consumes the normal quota.
        def run(prompt, attempt):
            task = "行为观察提取" if "tasks" in payload else "用户画像生成"
            trace = Generation(site.uid, task, sorted(fields), attempt)
            try:
                result = generate(prompt, payload, trace)
                check_output(result, fields, bool(payload.get("memory_candidates")))
            except Exception as error:
                trace.send(error)
                raise
            trace.send()
            return result

        def submit(prompt, attempt=1):
            return resources.llm.submit(
                priority * 100 + rank, run, prompt, attempt
            ).result()

        try:
            return submit(instruction)
        except ModelOutputError as exc:
            return submit(
                instruction
                + f" 上次输出有误（{exc}），请重新生成完整 JSON，不要添加外层包装。",
                attempt=2,
            )

    for field, (kinds, instruction) in SCOPES.items():
        if not any(
            OBSERVATIONS[code].calculator == SUMMARIES[field][0]
            for code in work.targets
        ):
            cache[field] = old.get(field, {"token": None, "part": None})
            continue
        inputs = {
            key: row
            for key, row in selected.items()
            if category(row) in kinds
            and not (field == "current_focus" and row.get("long_term_preference"))
        }
        if field == "preferences":
            inputs.update({key: valid[key] for key in preferences})
        token = digest(
            [
                "extract-v1",
                instruction,
                inputs,
                os.getenv("LLM_MODEL"),
                terms,
                LIMITS[field],
            ]
        )
        if token == old.get(field, {}).get("token"):
            cache[field] = old[field]
        else:
            cache[field] = {"token": token, "part": None}
            if inputs:
                jobs[field] = inputs
    if report:
        report(
            f"用户记忆与行为观察：待提取 {len(jobs)} 项摘要，待核对 {len(work.targets)} 个观察方向"
        )
    if jobs:
        extract(jobs, cache, blocked, request)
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

    memories = cache.get("preferences", {}).get("memories", [])
    if work.preference_work:
        claims.extend(
            {"kind": "memory", "field": "preferences", **memory} for memory in memories
        )

    profile_cache = cache["profiles"] = {
        field: entry
        for field, entry in old.get("profiles", {}).items()
        if field in SCOPES and field in PROFILES and PROFILES[field].enabled
    }
    pending = {}
    for model in PROFILES.values():
        if not model.enabled or model.code not in work.models:
            continue
        field = model.code
        pieces = []
        if field == "preferences":
            pieces.extend((memory["text"], memory["refs"]) for memory in memories)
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
        semantic = field in SCOPES and (
            parts.get(field) or (field == "preferences" and memories)
        )
        policy = digest(
            [model.model_dump(), terms, os.getenv("LLM_MODEL"), bool(semantic)]
        )
        token = digest([policy, pieces])
        if semantic and pieces:
            if profile_cache.get(field, {}).get("token") != token:
                profile_cache[field] = {
                    "token": token,
                    "part": None,
                    "policy": policy,
                    "evidence": [digest(piece) for piece in pieces],
                }
                pending[field] = pieces
            continue
        profile_cache.pop(field, None)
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
    if report:
        report(
            f"用户画像：核对 {len(work.models)} 个模型，其中 {len(pending)} 个需调用大模型合成"
        )
    if pending:
        synthesize(pending, profile_cache, old.get("profiles", {}), blocked, request)
    for field, entry in profile_cache.items():
        if field not in work.models:
            continue
        model = PROFILES[field]
        part = entry["part"]
        values = [{"kind": "profile", "field": field, **part}] if part else []
        if work.cached("profile", model, entry["token"]) is None:
            work.record("profile", model, entry["token"], values)
        claims.extend(values)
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
