"""Per-subject publication, evidence validation and recoverable jobs."""

import os
import re
import time
from collections import defaultdict
from concurrent.futures import wait
from datetime import timedelta

from backend.common.config import digest, encode, timestamp
from backend.common.llm import generate
from backend.common.mem0 import Engine
from backend.lifecycle.policy import category, evaluate, weight
from backend.storage.knowledge import (
    annotate,
    manifest_entry,
    profile_fields,
    restore,
    verified_claims,
)
from backend.storage.local import LocalStore
from backend.storage.observations import observations
from backend.storage.registry import BY_NAME, CONFIG_VERSION, OBSERVATIONS, PROFILES
from backend.sync.compute import Work, source
from backend.sync.compute import version as site_version
from backend.sync.journal import Journal, exclusive
from backend.sync.spark import acknowledge
from backend.tasks.pools import Resources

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


class DeferredCall(Exception):
    """Scheduling window closed or quota exhausted."""


def summarize(field, selected):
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


def document_claim(key, row, state):
    from backend.lifecycle.policy import DAYS

    kind = category(row) or "基本信息"
    action = row.get("action") or kind
    meta = {
        "record_type": "document",
        "source_name": kind,
        "source_type": action,
        "document_id": key,
        "status": state,
    }
    if kind in DAYS:
        meta["source_code"] = f"{BY_NAME[kind].id:02d}"
    if row.get("occurred_at"):
        at = timestamp(row["occurred_at"])
        meta.update(
            event_date=at.date().isoformat(),
            event_day=int(at.strftime("%Y%m%d")),
            occurred_at=at.isoformat(),
            event_ms=int(at.timestamp() * 1000),
        )
    for field in ("article_id", "title_at_event", "topic"):
        if row.get(field):
            meta[field] = row[field]
    # Embed the event itself, never a guessed summary of the article.
    skip = {
        "event_id",
        "record_id",
        "message_id",
        "session_id",
        "activity_type",
        "occurred_at",
        "action",
        "article_id",
        "consent",
    }
    detail = "，".join(
        f"{k}={v}" for k, v in row.items() if k not in skip and v is not None
    )
    text = f"{kind} {action if action != kind else ''} {meta.get('occurred_at', '')} {detail}".strip()
    return {
        "kind": "fact",
        "field": kind,
        "text": text,
        "refs": [key],
        "document": meta,
    }


def build(
    site, docs, previous=None, *, work, states, cached_facts=None, resources, priority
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
                priority * 100 + ranks[field], summarize, field, inputs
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


class Site(LocalStore):
    def __init__(self, user="zhang", dataset="baseline"):
        if dataset not in ("baseline", "extended"):
            raise ValueError("未知数据集")
        self.tenant = os.getenv("MEM0_TENANT", "demo")
        self.dataset = dataset
        namespace = digest([self.tenant, dataset, None])
        super().__init__(namespace, user, extended=dataset == "extended")
        scope = digest([self.tenant, dataset, self.uid, self.get("instance")])
        self.subject = f"{self.uid}-{dataset}-{scope[:16]}"
        self.engine = Engine(self.subject)
        self.topics = {t for a in self.articles.values() for t in a["topics"]}

    def blocked(self, text):
        return block_filter(self.get("blocked", []))(text)

    def sync_status(self, version):
        state, attempt, retry, error, priority, unconfirmed = self.execute(
            """SELECT j.state,j.attempt,j.next_retry,j.error,p.priority,
            (SELECT count(*) FROM site_change_log WHERE owner_id=r.owner_id AND confirmed_at IS NULL)
            FROM site_revision r LEFT JOIN site_pending p ON p.owner_id=r.owner_id
            LEFT JOIN site_jobs j ON j.owner_id=r.owner_id AND j.version=%s
            WHERE r.owner_id=%s""",
            (version, self.owner),
        ).fetchone()
        if not state or (priority is not None and state == "succeeded"):
            state = "queued"
        return {
            "state": state,
            "attempt": attempt or 0,
            "next_retry": retry or 0,
            "error": error,
            "priority": priority,
            "unconfirmed": unconfirmed,
        }

    def version(self, docs=None):
        return site_version(self)

    def manifest(self):
        pub = self.get("published")
        if not pub or pub["version"] != self.version():
            raise RuntimeError("画像未发布或已失效，请先同步")
        return pub

    def publication(self):
        """Full verified export for offline auditing only."""
        pub = self.manifest()
        rows = {r["id"]: r for r in self.engine.rows()}
        pub["memories"] = {
            mid: restore(c, rows[mid]) for mid, c in pub["memories"].items()
        }
        pub["fields"] = profile_fields(
            {mid: c for mid, c in pub["memories"].items() if c["kind"] == "profile"}
        )
        if self.version() != pub["version"]:
            raise RuntimeError("来源已变更")
        return pub

    def profiles(self):
        pub = self.manifest()
        rows = self.engine.rows(knowledge_level="profile", status="active")
        result = profile_fields(verified_claims(pub, rows, "profile", self.visible()))
        if self.version() != pub["version"]:
            raise RuntimeError("来源已变更")
        return result

    def job(self):
        v = self.version()
        with self.write():
            self.execute(
                "INSERT INTO site_jobs(owner_id,version,state,attempt,next_retry,error) VALUES(%s,%s,'queued',0,0,NULL) ON DUPLICATE KEY UPDATE NOTHING",
                (self.owner, v),
            )
        row = self.execute(
            "SELECT state,attempt,next_retry,error FROM site_jobs WHERE owner_id=%s AND version=%s",
            (self.owner, v),
        ).fetchone()
        return {
            "version": v,
            "state": row[0],
            "attempt": row[1],
            "next_retry": row[2],
            "error": row[3],
        }

    def sync(
        self, force=False, automatic=False, audit=False, *, resources=None, priority=1
    ):
        if resources is None:
            with Resources() as shared:
                return self.sync(
                    force, automatic, audit, resources=shared, priority=priority
                )
        with exclusive(self, automatic) as acquired:
            if not acquired:
                return {"state": "busy"}
            job = self.job()
            v = job["version"]
            self.engine.task_id = v
            journal = Journal(self, v)
            pending = self.execute(
                "SELECT 1 FROM site_pending WHERE owner_id=%s", (self.owner,)
            ).fetchone()
            if (
                not pending
                and not force
                and job["state"] == "succeeded"
                and (self.get("published") or {}).get("version") == v
            ):
                if automatic and not audit:
                    return job
                pub = self.manifest()
                rows = {
                    r["id"]: r
                    for r in self.engine.rows()
                    if (r.get("metadata") or {}).get("write_key")
                }
                if rows.keys() == pub["memories"].keys() and "fields" not in pub:
                    try:
                        for mid, entry in pub["memories"].items():
                            restore(entry, rows[mid])
                    except RuntimeError:
                        pass  # Reconcile the inconsistent snapshot below.
                    else:
                        if audit:
                            journal.counts["kept"] = len(rows)
                            journal.audit("verified")
                        return job
            if automatic and (
                job["state"] == "failed" or job["next_retry"] > time.time()
            ):
                return job

            attempt = 0 if job["state"] == "succeeded" or force else job["attempt"]

            def update(state, retry=0, error=None):
                self.execute(
                    "UPDATE site_jobs SET updated_at=current_timestamp,state=%s,attempt=%s,next_retry=%s,error=%s WHERE owner_id=%s AND version=%s",
                    (state, attempt + 1, retry, error, self.owner, v),
                )

            with self.write():
                if self.version() != v or journal.watermark() != journal.mark:
                    update("superseded")
                    journal.audit("superseded")
                    return {"state": "superseded", "version": v}
                update("running")
                # Also recover interrupted maintenance/manual jobs without new events.
                self.execute(
                    """INSERT INTO site_pending(owner_id,changed_at,priority)
                    VALUES(%s,clock_timestamp() AT TIME ZONE 'UTC',%s)
                    ON DUPLICATE KEY UPDATE NOTHING""",
                    (self.owner, priority),
                )
                published = self.get("published")
                previous = published or self.get("sync_base")
                self.set("sync_base", previous)
                self.set("published", None)
            try:
                journal.recover(previous)
                # Keep the target metadata stable across a lost HTTP response.
                plan = self.get("sync_plan") or {}
                retry = (
                    plan.get("version") == v and plan.get("watermark") == journal.mark
                )
                work = Work(
                    self,
                    previous,
                    journal.mark,
                    force
                    or (
                        audit
                        and published
                        and published.get("config") == CONFIG_VERSION
                    )
                    or not published
                    or bool(plan),
                )
                docs = work.docs
                states = evaluate(docs, work.now)
                existing = work.existing(states)
                source_hashes = work.hashes
                cached = (
                    {}
                    if force
                    else journal.cached_facts(previous, existing, source_hashes)
                )
                summary_inputs, claims = build(
                    self,
                    docs,
                    plan if retry else previous,
                    cached_facts=cached,
                    work=work,
                    states=states,
                    resources=resources,
                    priority=priority,
                )
                if v != self.version():
                    raise RuntimeError("加工期间源发生变化")
                dates = {k: {"occurred_at": v[1]} for k, v in work.index.items()}
                revisions = annotate(self, claims, plan if retry else previous, dates)
                with self.write():
                    if work.updates:
                        self.execute(
                            """UPDATE memory_compute_state SET dirty=true,status='running'
                            WHERE owner_id=%s AND (object_type,object_code) IN %s""",
                            (self.owner, tuple(work.updates)),
                        )
                    self.set(
                        "sync_plan",
                        {
                            "config": CONFIG_VERSION,
                            "version": v,
                            "watermark": journal.mark,
                            "summary_inputs": summary_inputs,
                            "memories": {
                                str(i): manifest_entry(c) for i, c in enumerate(claims)
                            },
                        },
                    )
                subset = {
                    mid: c
                    for mid, c in (previous or {}).get("memories", {}).items()
                    if mid not in work.carry
                }
                journal.counts["kept"] += len(work.carry)
                journal.counts.update(
                    read_sources=len(docs),
                    read_index=len(existing),
                    computed=len(work.updates),
                )
                mapping = self.engine.reconcile(
                    claims,
                    partial=work.partial,
                    previous={"memories": subset},
                    journal=journal,
                    existing=existing,
                    resources=resources,
                )
                fields = profile_fields(
                    {mid: c for mid, c in mapping.items() if c["kind"] == "profile"}
                )
                with self.write():
                    if self.version() != v or journal.watermark() != journal.mark:
                        update("superseded")
                        raise RuntimeError("过时任务禁止发布")
                    if lease_id := getattr(resources, "lease_id", None):
                        if not self.execute(
                            "SELECT 1 FROM profile_lease WHERE execution_id=%s AND owner_id=%s AND expires>extract(epoch FROM clock_timestamp()) FOR UPDATE",
                            (lease_id, self.owner),
                        ).fetchone():
                            raise DeferredCall()
                    progress = work.commit()
                    journal.confirm(mapping, previous)
                    self.set("sync_plan", None)
                    self.set("profile_revisions", revisions)
                    self.set(
                        "published",
                        {
                            "version": v,
                            "summary_inputs": summary_inputs,
                            "source_hashes": source_hashes,
                            **progress,
                            "memories": work.carry
                            | {mid: manifest_entry(c) for mid, c in mapping.items()},
                            "as_of": self.now.isoformat(),
                        },
                    )
                    self.execute(
                        "DELETE FROM site_pending WHERE owner_id=%s", (self.owner,)
                    )
                    acknowledge(self)
                    update("succeeded")
                return dict(
                    job,
                    state="succeeded",
                    attempt=attempt + 1,
                    next_retry=0,
                    error=None,
                    memories=len(mapping) + len(work.carry),
                    fields=sorted(
                        set(fields)
                        | {
                            c["field"]
                            for c in work.carry.values()
                            if c["kind"] == "profile"
                        }
                    ),
                    computed=sorted(k for _, k in work.updates),
                    read_sources=len(docs),
                    changes=journal.counts,
                )
            except DeferredCall:
                with self.write():
                    self.execute(
                        "UPDATE memory_compute_state SET status='pending' WHERE owner_id=%s AND status='running'",
                        (self.owner,),
                    )
                    self.execute(
                        "UPDATE site_jobs SET state='queued',attempt=%s,next_retry=0 WHERE owner_id=%s AND version=%s",
                        (attempt, self.owner, v),
                    )
                raise
            except Exception as exc:
                n = attempt
                with self.write():
                    self.execute(
                        "UPDATE memory_compute_state SET status='failed' WHERE owner_id=%s AND status='running'",
                        (self.owner,),
                    )
                    if self.version() != v or journal.watermark() != journal.mark:
                        update("superseded")
                        journal.audit("superseded", type(exc).__name__)
                    else:
                        journal.audit(
                            "retry_wait" if n < 3 else "failed", type(exc).__name__
                        )
                        update(
                            "retry_wait" if n < 3 else "failed",
                            time.time() + [5, 30, 120, 0][min(n, 3)],
                            type(exc).__name__,
                        )
                raise
