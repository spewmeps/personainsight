"""Derive evidence-backed profiles and observations from eligible facts."""

import os
import re
from collections import defaultdict
from datetime import timedelta
from functools import cache as memoize

from personainsight.core.config import digest, encode, timestamp
from personainsight.engine.compute import source
from personainsight.engine.facts import document_claim
from personainsight.engine.lifecycle.policy import category, deadline, evaluate, weight
from personainsight.engine.observation_prompt import (
    EVIDENCE_MAP,
    FIELD_NAMES,
    NUMBERS,
    SCOPES,
)
from personainsight.engine.observations import observations
from personainsight.models.registry import BY_NAME, OBSERVATIONS, PROFILES, SOURCES
from personainsight.providers.langfuse import Generation, configured
from personainsight.providers.llm import ModelOutputError

LIMITS = {field: rule.parameters["max_chars"] for field, rule in SCOPES.items()}


# Older snapshots store a complete multi-line feed in the title column.
LABELS = {
    "文章标题": "title",
    "标题": "title",
    "文章摘要": "summary",
    "摘要": "summary",
    "技术要素": "technical_elements",
    "文章技术要素": "technical_elements",
    "作者": "author",
    "文章作者": "author",
    "文章类型": "format",
}


def model_record(row, articles, blocked):
    item = dict(row, source_id=f"{BY_NAME[category(row)].id:02}")
    context = row.get("entity_context")
    if context and category(row) in (
        "浏览内容",
        "收藏内容",
        "点赞内容",
        "分享内容",
        "发布内容",
    ):
        lines = context.splitlines()
        parsed = defaultdict(list)
        field = None
        for line in lines:
            label, sep, value = (
                line.partition("：") if "：" in line else line.partition(":")
            )
            if sep and label.strip() in LABELS:
                field = LABELS[label.strip()]
                parsed[field].append(value.strip())
            elif field:
                parsed[field].append(line)
        for name in ("title", "title_at_event"):
            if item.get(name) == context:
                item[name] = lines[0]
        for name, values in parsed.items():
            value = "\n".join(values).strip()
            if value:
                item.setdefault(name, value)
    article = articles.get(row.get("article_id"), {})
    for key in (
        "title",
        "summary",
        "excerpt",
        "topics",
        "technical_elements",
        "author",
        "authors",
    ):
        value = article.get(key)
        if value and value != context and not blocked(encode(value)):
            item.setdefault(key, value)
    return item


PREFERENCE = re.compile("以后|今后|长期|总是|每次|优先|习惯|偏好")
COMPLETED = re.compile("已(?:经)?(?:完成|结束|取消|撤销|关闭|验收)|选型完成|决定采用")


def explicit_preference(row):
    return row.get("long_term_preference") or PREFERENCE.search(
        row.get("content") or ""
    )


def check_output(result, fields, require_memories):
    if not isinstance(result, dict):
        raise ModelOutputError("模型未返回 JSON 对象")
    for field in sorted(fields):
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


FOLLOW = re.compile(
    "关注|跟进|追踪|跟踪|留意|订阅|感兴趣|留心|盯着|关心|持续了解|长期了解|保持了解|有兴趣"
)
RECENT = re.compile("最近|近期|这段时间|这几天|这周|本周|本月|目前|当前")


def follow_candidate(row, now):
    # A permanent preference in the same message must not extend a topic's TTL.
    text = row.get("content") or ""
    if not FOLLOW.search(text):
        return False
    end = (
        deadline({**row, "long_term_preference": False})
        if row.get("occurred_at")
        else None
    )
    return end is None or now < end


def preference_quote(entry, original):
    """Keep an exact preference span, including qualifications and exceptions."""
    quote = entry.get("quote") if isinstance(entry, dict) else original
    if not isinstance(quote, str) or not quote.strip() or quote not in original:
        return None
    text = quote.strip()
    # Some models return only the ID even for mixed messages. Split only at
    # a clear transition from a topic to a separate preference (or vice versa).
    if FOLLOW.search(text):
        for boundary in re.finditer(r"[，,。；;！!\n]", text):
            left = text[: boundary.start()].strip()
            right = text[boundary.end() :].strip()
            if (
                FOLLOW.search(left)
                and PREFERENCE.search(right)
                and not FOLLOW.search(right)
            ):
                return right
            if (
                PREFERENCE.search(left)
                and not FOLLOW.search(left)
                and FOLLOW.search(right)
            ):
                return left
        if not re.search("推荐|回答|回复|优先|偏好|格式|风格|推送", text):
            return None
    return text


def supported_observation(field, inputs, refs):
    rule = SCOPES[field]
    primary = {k: inputs[k] for k in refs if source(k, inputs[k]) not in rule.auxiliary}
    if not primary:
        return False
    if field == "content_preference":
        articles = {r["article_id"] for r in primary.values() if r.get("article_id")}
        return len(articles) >= rule.parameters["min_reading_articles"]
    distinct = {r.get("article_id") or k for k, r in primary.items()}
    if field == "focus":
        return len(distinct) >= rule.parameters["min_events"] or any(
            category(r) in ("关注的学术领域", "关注的技术要素")
            for r in primary.values()
        )
    if field == "preferences":
        return len(distinct) >= 2 or any(memory_candidate(r) for r in primary.values())
    return True


def extract(jobs, cache, blocked, request, follow_rows=None):
    rows = {key: row for inputs in jobs.values() for key, row in inputs.items()}
    rows.update(follow_rows or {})
    numbered = {str(index): key for index, key in enumerate(rows, 1)}
    follow_refs = {
        i: k for i, k in numbered.items() if follow_rows and k in follow_rows
    }
    tasks = {}
    allowed = {}
    for field, inputs in jobs.items():
        allowed[field] = {
            index: key for index, key in numbered.items() if key in inputs
        }
        rule = SCOPES[field]
        tasks[field] = {
            "direction": NUMBERS[rule.code],
            "primary_refs": [
                index
                for index, key in allowed[field].items()
                if source(key, inputs[key]) not in rule.auxiliary
            ],
            "field": rule.name,
            "rule": SCOPES[field].parameters["prompt"],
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
        EVIDENCE_MAP + "\n"
        '按 tasks 分别归纳观察。每个任务以字段名为键，值为 {"text":"结论","refs":[1]}，'
        "仅依据各任务 allowed_refs 中的记录，按 activity_type 区分行为主体，以 occurred_at 判断先后。引用支持结论的最少必要编号。忽略测试占位、纯链接与无意义数字，同一文章的重复动作不算独立证据。无依据返回空文本和空数组。不输出姓名工号。"
        '若 follow_candidates 非空，另返回 follows 数组，每项为 {"ref":1,"topic":"原文中的连续主题词","action":"follow"}。'
        "仅识别指定消息中本人明确关注或要求持续跟进的主题，取消时 action 为 unfollow。逐条判断，保留多主题。"
        "排除一次查询、代查、引用、假设、否定和转述。关注提取独立于观察的 primary_refs。"
        '若有 preferences 任务，必须在顶层另返回 "memories":[]，'
        "逐条检查所有 memory_candidates，返回全部符合长期偏好的原始编号，包括表达相同要求的不同消息。仅持续关注某主题不算交互偏好。"
        "只选仍有效且不冲突的原话，排除临时请求、推测和转述。"
        "特别注意：两类记忆独立且可同时成立。若某条消息同时声明关注和长期回答要求，例如“我关注甲，以后回答先给表格”，"
        "必须把该编号同时放入 follows 的 ref 和 memories 数组。不得因已选入 follows 而遗漏偏好。",
        {
            "tasks": tasks,
            "memory_candidates": list(candidates),
            "follow_candidates": list(follow_refs),
            "records": {index: rows[key] for index, key in numbered.items()},
        },
    )
    follows = []
    for item in result.get("follows", []) if follow_refs else []:
        if not isinstance(item, dict):
            continue
        key = follow_refs.get(str(item.get("ref")))
        topic = item.get("topic")
        action = item.get("action")
        if (
            not key
            or not isinstance(topic, str)
            or action not in ("follow", "unfollow")
        ):
            continue
        topic = topic.strip()
        if topic and topic in rows[key]["content"] and not blocked(topic):
            follows.append((key, topic, action))
    for field, inputs in jobs.items():
        part = validated(
            field, result.get(field), allowed[field], LIMITS[field], blocked
        )
        if part and not supported_observation(field, inputs, part["refs"]):
            part = None
        if field == "preferences":
            ids = result.get("memories") if candidates else []
            memories = {}
            for entry in ids:
                index = entry.get("ref") if isinstance(entry, dict) else entry
                key = candidates.get(str(index))
                if key is None:
                    continue
                text = preference_quote(entry, inputs[key]["content"])
                if text and not blocked(text):
                    memories.setdefault(text, set()).add(key)
            cache[field]["memories"] = [
                {"text": text, "refs": sorted(memories[text])}
                for text in sorted(memories)
            ]
        cache[field]["part"] = part
    return follows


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


def interests(site, docs, blocked, params=None, follows=()):
    params = params or OBSERVATIONS["technical_interest"].parameters
    views = defaultdict(list)
    saved = defaultdict(list)
    explicit = defaultdict(list)
    for key, topic, action in sorted(
        follows,
        key=lambda item: (
            timestamp(docs[item[0]]["occurred_at"])
            if docs[item[0]].get("occurred_at")
            else site.now,
            item[0],
        ),
    ):
        if action == "unfollow":
            explicit.pop(topic, None)
        else:
            explicit[topic].append(key)
    start = site.today - timedelta(days=params["window_days"] - 1)
    for k, r in docs.items():
        if k.startswith("relation:") and r["target"] in site.topics:
            explicit[r["target"]].append(k)
        if category(r) in ("关注的学术领域", "关注的技术要素"):
            t = r.get("topic") or r.get("subfield")
            if isinstance(t, str) and t.strip():
                explicit[t.strip()].append(k)
        if (
            r.get("action") not in ("view", "favorite")
            or timestamp(r["occurred_at"]) < start
        ):
            continue
        for topic in site.articles.get(r["article_id"], {}).get("topics", []):
            (views if r["action"] == "view" else saved)[topic].append(k)
    result = []
    for topic, refs in sorted(explicit.items()):
        if not blocked(topic):
            result.append((topic, sorted(set(refs)), True))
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
    return result + [
        (t, refs, False)
        for _, t, refs in sorted(inferred, reverse=True)[: params["top_k"]]
    ]


def interest_memories(docs, topics, blocked):
    for topic, refs, explicit in topics:
        if not explicit:
            continue
        recent = all(
            category(docs[k]) == "AI助手提问"
            and RECENT.search(docs[k].get("content") or "")
            for k in refs
        )
        yield {
            "kind": "memory",
            "field": "interests",
            "topic": topic,
            "text": ("用户近期明确关注" if recent else "用户明确关注") + topic,
            "refs": refs,
        }
    brands = defaultdict(list)
    for key, row in docs.items():
        brand = row.get("brand")
        if (
            category(row) == "订阅品牌"
            and isinstance(brand, str)
            and brand.strip()
            and not blocked(brand)
        ):
            brands[brand.strip()].append(key)
    for brand, refs in sorted(brands.items()):
        yield {
            "kind": "memory",
            "field": "interests",
            "topic": brand,
            "text": "用户已订阅品牌" + brand,
            "refs": sorted(refs),
        }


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
        code = source(k, r)
        if code == "question" and (
            r.get("role") != "user" or r.get("consent") is not True
        ):
            continue
        if code in SOURCES:
            groups[code].append(k)
    selected = {}
    for code, keys in groups.items():
        keys.sort(
            key=lambda key: (valid[key].get("occurred_at", ""), key), reverse=True
        )
        for key in keys[: SOURCES[code].sample_limit]:
            selected[key] = model_record(
                valid[key], getattr(site, "articles", {}), blocked
            )
    preferences = [
        key for key in groups["question"] if explicit_preference(valid[key])
    ][: SOURCES["question"].sample_limit]
    # Cache only selected, still valid evidence. A change to one scope does not
    # regenerate unrelated summaries or advance their versions.
    old = (previous or {}).get("summary_inputs", {})
    cache = {}
    parts = {}
    jobs = {}
    limits = resources.limits
    ranks = {"current_focus": limits.focus, "preferences": limits.preferences}

    @memoize
    def trace_w3id():
        if not configured():
            return ""
        key = site.identity_id
        identity = valid.get(key, {})
        if key not in docs:
            identity = site.visible([key]).get(key, {})
            if identity and (
                not enabled(identity)
                or (terms and blocked(encode(identity)))
                or evaluate({key: identity}, site.now)[key] != "active"
            ):
                return ""
        value = identity.get("w3id")
        return value.strip() if isinstance(value, str) else ""

    def request(fields, instruction, payload):
        w3id = trace_w3id()
        rank = min(
            (ranks.get(field, limits.focus) for field in fields), default=limits.focus
        )
        template = {field: {"text": "", "refs": []} for field in fields}
        if "tasks" in payload and "preferences" in fields:
            template["memories"] = []
        if payload.get("follow_candidates"):
            template["follows"] = []
            both = set(payload["follow_candidates"]).intersection(
                payload["memory_candidates"]
            )
            if both:
                instruction += f" 本次需独立检查两种记忆的编号为 {sorted(both)}。"
        instruction += (
            " 严格按以下顶层结构返回，所有键必须保留，无依据时保留空值："
            + encode(template)
        )

        # Resubmit through the same meter so correction consumes the normal quota.
        def run(prompt, attempt):
            task = "行为观察提取" if "tasks" in payload else "用户画像生成"
            trace = Generation(site.uid, w3id, task, sorted(fields), attempt)
            try:
                result = generate(prompt, payload, trace)
                check_output(result, fields, bool(payload.get("memory_candidates")))
                if payload.get("follow_candidates") and not isinstance(
                    result.get("follows"), list
                ):
                    raise ModelOutputError("模型未返回 follows 数组")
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

    for field, rule in SCOPES.items():
        if rule.code not in work.targets:
            cache[field] = old.get(field, {"token": None, "part": None})
            continue
        inputs = {
            key: row
            for key, row in selected.items()
            if source(key, row) in rule.sources
            and not (
                field == "current_focus"
                and row.get("long_term_preference")
                and not re.search(
                    "正在|负责|进行中|选型|未决|待解决", row.get("content") or ""
                )
            )
            and not (
                field == "content_preference"
                and source(key, row) == "share"
                and not any(
                    row.get(k)
                    for k in ("format", "summary", "excerpt", "title", "title_at_event")
                )
            )
        }
        if field == "preferences":
            inputs.update(
                {key: model_record(valid[key], {}, blocked) for key in preferences}
            )
        token = digest(
            [
                "extract-v4",
                EVIDENCE_MAP,
                rule.model_dump(),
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
            if any(source(k, r) not in rule.auxiliary for k, r in inputs.items()):
                jobs[field] = inputs
    if report:
        report(
            f"用户记忆与行为观察：待提取 {len(jobs)} 项摘要，待核对 {len(work.targets)} 个观察方向"
        )
    # Keep explicit declarations independent of observation sampling. Reuse
    # unchanged messages, coalesce the first batch with the observation call.
    declarations = {}
    if work.topic_work:
        pending_rows = {}
        for key in groups["question"]:
            row = valid[key]
            if not follow_candidate(row, site.now):
                continue
            token = digest(["follow-v1", row, terms, os.getenv("LLM_MODEL")])
            prior = old.get("declarations", {}).get(key, {})
            if prior.get("token") == token:
                declarations[key] = prior
            else:
                declarations[key] = {"token": token, "values": []}
                pending_rows[key] = model_record(row, {}, blocked)
        keys = list(pending_rows)
        for start in range(0, len(keys), 20):
            batch = {k: pending_rows[k] for k in keys[start : start + 20]}
            for key, topic, action in extract(jobs, cache, blocked, request, batch):
                declarations[key]["values"].append([topic, action])
            jobs = {}
    else:
        declarations = old.get("declarations", {})
    cache["declarations"] = declarations
    if jobs:
        extract(jobs, cache, blocked, request)
    for field in SCOPES:
        part = cache[field]["part"]
        if part and not blocked(part["text"]):
            parts[field] = part
        else:
            cache[field]["part"] = None

    topic_work = work.topic_work
    follows = [
        (k, t, a) for k, entry in declarations.items() for t, a in entry["values"]
    ]
    topics = interests(site, valid, blocked, follows=follows) if topic_work else []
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
        part = parts.get(FIELD_NAMES.get(rule.calculator, rule.code))
        if rule.code in work.targets:
            evidence = {k: r for k, r in valid.items() if source(k, r) in rule.sources}
            history = review_history if rule.calculator == "experience" else {}
            extra = part
            if rule.calculator == "technical_interest":
                extra = [part, topics, site.now.date().isoformat(), site.articles]
            elif rule.calculator == "active_days":
                extra = site.now.date().isoformat()
            token = digest([rule.model_dump(), evidence, history, extra, terms])
        values = work.cached("observation", rule, token)
        if values is None:
            if token is None:
                raise RuntimeError("观察状态不完整，需完整对账")
            values = observations(
                site, evidence, topics, part, history, blocked, rule=rule
            )
            work.record("observation", rule, token, values)
        results[rule.code] = values
        claims.extend(values)

    interest_claims = (
        list(interest_memories(valid, topics, blocked))
        if topic_work
        else work.reused["memory", "interests"]
    )
    claims.extend(interest_claims)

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
            # Pack whole topics individually so omitted topics contribute no refs.
            pieces.extend(
                (m["text"].removeprefix("用户") + "。", m["refs"])
                for m in interest_claims
            )
            pieces.extend(
                ("近期阅读和收藏显示，可能关注" + topic + "。", refs)
                for topic, refs, explicit in topics
                if not explicit
            )
        for code in model.observations:
            pieces.extend(
                (c["text"], sorted(set(c["refs"])))
                for c in results.get(code, [])
                if not (
                    model.generator == "interests"
                    and c.get("topic")
                    and c["text"].startswith("近期在")
                )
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
                if len(combined) > model.max_chars and (
                    text or model.generator == "interests"
                ):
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
