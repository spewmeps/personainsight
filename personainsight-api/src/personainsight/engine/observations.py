"""Website evidence routing and bounded, evidence-backed observations."""

from collections import defaultdict

from personainsight.core.config import timestamp
from personainsight.engine.lifecycle.policy import DAYS, category
from personainsight.engine.observation_prompt import MEMORY_SOURCES
from personainsight.models.registry import BY_NAME, GROUP_DEFS, OBSERVATIONS, PROFILES

CATEGORIES = {s.name: tuple(s.groups) for s in BY_NAME.values() if s.enabled}
GROUPS = {k: v["name"] for k, v in GROUP_DEFS.items()}
RULES = {k: v["rule"] for k, v in GROUP_DEFS.items()}
DIRECTIONS = {
    k: tuple(o.name for o in OBSERVATIONS.values() if o.enabled and o.group == k)
    for k in GROUPS
}
MODELS = {k: (p.name, p.rule) for k, p in PROFILES.items() if p.enabled}
DIRECTION_GROUP = {o.name: o.group for o in OBSERVATIONS.values() if o.enabled}


# Keep the original evidence categories for historical records and model routing.
def catalog_name(name):
    if name == "关注的技术要素":
        return None
    return "评论内容" if name == "发布评论" else name


def catalog_directions(members):
    codes = {member.code for member in members}
    for rule in OBSERVATIONS.values():
        matched = codes.intersection(rule.sources)
        if rule.enabled and matched:
            yield rule.name + ("（辅助）" if matched.issubset(rule.auxiliary) else "")


def catalog():
    grouped = defaultdict(list)
    for original in CATEGORIES:
        if name := catalog_name(original):
            grouped[name].append(BY_NAME[original])

    return {
        "groups": [
            {"key": k, "name": name, "directions": DIRECTIONS[k], "rule": RULES[k]}
            for k, name in GROUPS.items()
        ],
        "models": [
            {
                "key": k,
                "name": name,
                "rule": rule,
                "inputs": {
                    "interests": ["明确关注"],
                    "identity_expertise": ["基本资料"],
                    "preferences": ["长期偏好"],
                }.get(k, [])
                + [
                    OBSERVATIONS[code].name
                    + ("（按需）" if code == "cooperation" else "")
                    for code in PROFILES[k].observations
                    if OBSERVATIONS[code].enabled
                ],
            }
            for k, (name, rule) in MODELS.items()
        ],
        "sources": [
            {
                "id": BY_NAME[name].id,
                "name": name,
                "groups": tuple(
                    k for k in GROUPS if any(k in member.groups for member in members)
                ),
                "memory": MEMORY_SOURCES.get(BY_NAME[name].code),
                "directions": list(catalog_directions(members)),
                "ttl": f"{DAYS[name]} 天"
                if DAYS[name]
                else "长期保留"
                if name in ("火花奖", "创新先锋")
                else "按状态",
            }
            for name, members in grouped.items()
        ],
    }


def observations(site, docs, topics, part, review_history, blocked, *, rule):
    by = defaultdict(list)
    for key in sorted(docs, key=lambda k: docs[k].get("occurred_at", ""), reverse=True):
        by[category(docs[key])].append(key)
    # Superseded reviews may support a dated comparison only, never a current skill.
    docs = {**docs, **review_history}
    result = []
    params = rule.parameters

    def emit(text, refs, topic=None, expertise=None):
        direction = rule.name
        refs = list(dict.fromkeys(refs))
        if not refs or blocked(text):
            return
        group = DIRECTION_GROUP[direction]
        if any(group not in CATEGORIES.get(category(docs[k]), ()) for k in refs):
            raise ValueError("观察引用了范围以外的来源")
        articles = {docs[k]["article_id"] for k in refs if docs[k].get("article_id")}
        item = {
            "kind": "observation",
            "field": direction,
            "text": text,
            "refs": refs,
            "group": group,
            "article_count": len(articles),
        }
        if topic:
            item["topic"] = topic
        if expertise:
            item["expertise"] = expertise
        result.append(item)

    def day(k):
        return timestamp(docs[k]["occurred_at"]).date()

    def unique(keys, field):
        return {docs[k][field] for k in keys}

    def most(keys, field):
        groups = defaultdict(list)
        for k in keys:
            if docs[k].get(field):
                groups[docs[k][field]].append(k)
        return max(groups.items(), key=lambda pair: len(pair[1]), default=(None, []))

    views = by["浏览内容"]
    calc = rule.calculator
    for item in part or []:
        expert = item.get("expertise")
        text = item["text"]
        if expert and expert["assessment_type"] != "insufficient":
            label = "推测" if expert["assessment_type"] == "inferred" else "已核实任职"
            text = (
                f"{expert['domain']}（{label}，{expert['expert_assessment']}）。{text}"
            )
        emit(text, item["refs"], item.get("topic"), expert)
    if calc == "technical_interest":
        registrations = defaultdict(list)
        for key in by["报名"]:
            activity = docs[key].get("activity")
            if isinstance(activity, str) and activity.strip():
                registrations[activity.strip()].append(key)
        for activity, refs in registrations.items():
            emit(f"用户报名了「{activity}」，对该活动感兴趣。", refs, activity)
        for topic, refs, explicit in topics:
            if explicit:
                continue
            days = len({day(k) for k in refs if docs[k].get("action") == "view"})
            count = len(
                {
                    docs[k]["article_id"]
                    for k in refs
                    if docs[k].get("action") == "favorite"
                }
            )
            emit(
                f"近期在 {days} 天浏览过{topic}相关内容，收藏了 {count} 篇相关文章，可能关注该方向。",
                refs,
                topic,
            )
        # Compare two equal spans. Keep all observations distinct from explicit follows.
        periods = defaultdict(lambda: [[], []])
        for key in views:
            for topic in set(
                site.articles.get(docs[key]["article_id"], {}).get("topics", [])
            ):
                if not blocked(topic):
                    periods[topic][
                        int((site.today.date() - day(key)).days < 15)
                    ].append(key)
        changes = [
            (abs(len(b) - len(a)), t, a, b)
            for t, (a, b) in periods.items()
            if a and b and len(unique(a + b, "article_id")) > 1 and len(a) != len(b)
        ]
        if changes:
            _, topic, a, b = max(changes)
            emit(
                f"{topic}相关浏览从前 15 天的 {len(a)} 次变为近 15 天的 {len(b)} 次。",
                a + b,
                topic,
            )
        topic, searches = most(by["搜索"], "topic")
        if len(searches) >= params["min_events"]:
            emit(
                f"近 {DAYS['搜索']} 天曾 {len(searches)} 次检索{topic}，反复查找该主题的资料。",
                searches,
                topic,
            )

    if calc == "content_preference":
        fmt, reads = most(views, "format")
        if (
            len(unique(reads, "article_id")) >= params["min_articles"]
            and len({day(k) for k in reads}) >= params["min_active_days"]
        ):
            emit(
                f"近 {DAYS['浏览内容']} 天反复阅读「{fmt}」类内容，涉及 {len(unique(reads, 'article_id'))} 篇文章。这是行为线索。",
                reads,
            )
    if calc == "experience":
        skills = [
            k
            for k in by["擅长领域"]
            if all(docs[k].get(f) for f in ("reviewer", "evidence", "skill", "level"))
        ]
        if skills:
            refs = skills[:3]
            emit(
                "近期技能评审记录显示，"
                + "、".join(f"{docs[k]['skill']}（{docs[k]['level']}）" for k in refs)
                + "。",
                refs,
            )
            r = docs[skills[0]]
            if r.get("project"):
                emit(
                    f"在{r['project']}的{r['skill']}实践中，{r['evidence']}",
                    skills[:1],
                )
            for k in skills:
                prior = next(
                    (
                        j
                        for j in sorted(review_history, key=day, reverse=True)
                        if docs[j].get("skill") == docs[k]["skill"]
                        and docs[j].get("level")
                        and docs[j].get("occurred_at")
                        and docs[k].get("occurred_at")
                        and day(j) < day(k)
                        and docs[j]["level"] != docs[k]["level"]
                    ),
                    None,
                )
                if prior:
                    emit(
                        f"{docs[k]['skill']}的评审记录从{docs[prior]['level']}变为{docs[k]['level']}。",
                        [prior, k],
                    )
                    break
    if calc == "responsibility":
        owners = [
            k
            for k in by["技术要素Owner"]
            if docs[k].get("scope") and docs[k].get("element")
        ][:2]
        if owners:
            emit(
                "职责记录包括"
                + "、".join(f"{docs[k]['element']}的{docs[k]['scope']}" for k in owners)
                + "。",
                owners,
            )
    if calc == "task":
        tasks = [
            k
            for k in by["难题揭榜"]
            if all(
                docs[k].get(f)
                for f in ("project", "topic", "contribution", "task_id", "challenge")
            )
            and docs[k].get("status") in ("已揭榜", "方案复核", "联合攻关", "待验收")
        ]
        if tasks:
            k = tasks[0]
            r = docs[k]
            emit(
                f"{r['project']}的{r['topic']}处于{r['status']}阶段，本人分工为{r['contribution']}。",
                [k],
            )
            for k in tasks:
                r = docs[k]
                linked = [
                    j
                    for j in by["接口专家领域"]
                    if docs[j].get("task_id") == r["task_id"]
                    and r["challenge"] in docs[j].get("request", "")
                ]
                if linked:
                    emit(
                        f"{r['project']}尚需处理「{r['challenge']}」，该问题也出现在同一任务的技术咨询中。",
                        [k, linked[0]],
                    )
                    break
    if calc == "cooperation":
        name, contacts = most(
            [k for k in by["接口专家领域"] if docs[k].get("response")], "requester"
        )
        if len(contacts) > 1:
            emit(
                f"针对{name}发起的 {len(contacts)} 次咨询提供了技术答复，涉及"
                + "、".join(sorted(unique(contacts, "domain")))
                + "。",
                contacts,
            )
    if calc == "responsibility":
        roles = [
            k
            for k in by["加入的会战/突击队"]
            if all(docs[k].get(f) for f in ("team", "role", "action"))
        ][:2]
        if roles:
            emit(
                "；".join(
                    f"在{docs[k]['team']}中以{docs[k]['role']}身份参与{docs[k]['action']}"
                    for k in roles
                )
                + "。",
                roles,
            )
        roots = [
            k
            for k in by["根技术领军/成员"]
            if all(docs[k].get(f) for f in ("root", "role", "activity", "contribution"))
        ]
        if roots:
            k = roots[0]
            r = docs[k]
            emit(
                f"在{r['root']}方向记录的角色为{r['role']}，参与{r['activity']}。",
                [k],
            )
    if calc == "achievement":
        for kind in ("火花奖", "创新先锋"):
            if by[kind]:
                k = by[kind][0]
                r = docs[k]
                if r.get("subject") and r.get("participation") and r.get("outcome"):
                    emit(
                        f"{kind}团队项目「{r['subject']}」记录为{r['outcome']}，本人参与{r['participation']}。",
                        [k],
                    )
    if calc == "active_days":
        refs = [
            k
            for ids in by.values()
            for k in ids
            if docs[k].get("occurred_at")
            and (site.now.date() - day(k)).days < params["window_days"]
        ]
        days = len({day(k) for k in refs})
        if days >= params["min_active_days"]:
            emit(f"近{params['window_days']}天内有{days}个活跃日。", refs)
    return result
