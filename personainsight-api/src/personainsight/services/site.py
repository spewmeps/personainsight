"""Per-subject publication, evidence validation and recoverable jobs."""

import os
import time
from collections import Counter

from personainsight.core.config import DEFAULT_USER, digest
from personainsight.engine.compute import Work
from personainsight.engine.compute import version as site_version
from personainsight.engine.knowledge import (
    annotate,
    manifest_entry,
    profile_fields,
    restore,
    verified_claims,
)
from personainsight.engine.lifecycle.policy import evaluate
from personainsight.engine.profiles import block_filter, build
from personainsight.models.registry import CONFIG_VERSION
from personainsight.providers.llm import generate
from personainsight.providers.memory.mem0.client import Engine
from personainsight.repositories.journal import Journal, exclusive
from personainsight.repositories.local import LocalStore
from personainsight.workers.diagnostics import diagnostic
from personainsight.workers.pools import Resources
from personainsight.workers.spark import acknowledge


class DeferredCall(Exception):
    """Scheduling window closed or quota exhausted."""


def report_levels(report, memories, updates):
    counts = Counter(entry["kind"] for entry in memories.values())
    computed = Counter(kind for kind, _ in updates)
    report(f"用户记忆：已发布 {counts['memory']} 条")
    for kind, label, unit in (
        ("observation", "行为观察", "个方向"),
        ("profile", "用户画像", "个模型"),
    ):
        action = f"计算 {computed[kind]} {unit}" if computed[kind] else "无需重算"
        report(f"{label}：{action}，已发布 {counts[kind]} 条")


class Site(LocalStore):
    def __init__(self, user=DEFAULT_USER, dataset="baseline", *, progress=None):
        if dataset not in ("baseline", "extended"):
            raise ValueError("未知数据集")
        self.tenant = os.getenv("MEM0_TENANT", "demo")
        self.dataset = dataset
        namespace = digest([self.tenant, dataset, None])
        super().__init__(
            namespace, user, extended=dataset == "extended", progress=progress
        )
        scope = digest([self.tenant, dataset, self.uid, self.get("instance")])
        self.subject = f"{self.uid}-{dataset}-{scope[:16]}"
        self.engine = Engine(self.subject)
        self.topics = {t for a in self.articles.values() for t in a["topics"]}

    def blocked(self, text):
        return block_filter(self.get("blocked", []))(text)

    def sync_status(self, version):
        state, attempt, retry, error, priority, unconfirmed, completed_at = (
            self.execute(
                """SELECT j.state,j.attempt_count,j.next_retry_at,j.error_message,p.priority,
            (SELECT count(*) FROM spark_persona_core_source_change_log WHERE owner_id=r.owner_id AND confirmed_at IS NULL),
            CASE WHEN j.state='succeeded' THEN j.updated_at END
            FROM spark_persona_core_source_revision r LEFT JOIN spark_persona_core_sync_pending_user p ON p.owner_id=r.owner_id
            LEFT JOIN spark_persona_core_sync_task j ON j.owner_id=r.owner_id AND j.version=%s
            WHERE r.owner_id=%s""",
                (version, self.owner),
            ).fetchone()
        )
        if not state or (priority is not None and state == "succeeded"):
            state = "queued"
        return {
            "state": state,
            "attempt": attempt or 0,
            "next_retry": retry or 0,
            "error": error,
            "priority": priority,
            "unconfirmed": unconfirmed,
            "completed_at": completed_at,
        }

    def version(self, docs=None):
        return site_version(self)

    def publication_current(self, pub):
        if not pub:
            return False
        legacy = "profiles" not in pub.get("summary_inputs", {})
        return pub.get("version") == site_version(self, legacy=legacy)

    def manifest(self):
        pub = self.get("published")
        if not self.publication_current(pub):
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
        if not self.publication_current(pub):
            raise RuntimeError("来源已变更")
        return pub

    def profiles(self):
        pub = self.manifest()
        rows = self.engine.rows(knowledge_level="profile", status="active")
        result = profile_fields(verified_claims(pub, rows, "profile", self.visible()))
        if not self.publication_current(pub):
            raise RuntimeError("来源已变更")
        return result

    def job(self):
        v = self.version()
        with self.write():
            self.execute(
                "INSERT INTO spark_persona_core_sync_task(owner_id,version,state,attempt_count,next_retry_at,error_message) VALUES(%s,%s,'queued',0,0,NULL) ON DUPLICATE KEY UPDATE NOTHING",
                (self.owner, v),
            )
        row = self.execute(
            "SELECT state,attempt_count,next_retry_at,error_message FROM spark_persona_core_sync_task WHERE owner_id=%s AND version=%s",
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
        self,
        force=False,
        automatic=False,
        audit=False,
        *,
        resources=None,
        priority=1,
        report=None,
    ):
        if resources is None:
            with Resources() as shared:
                return self.sync(
                    force,
                    automatic,
                    audit,
                    resources=shared,
                    priority=priority,
                    report=report,
                )
        with exclusive(self, automatic) as acquired:
            if not acquired:
                return {"state": "busy"}
            job = self.job()
            v = job["version"]
            journal = Journal(self, v)
            pending = self.execute(
                "SELECT 1 FROM spark_persona_core_sync_pending_user WHERE owner_id=%s",
                (self.owner,),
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
                        if report:
                            report("来源和索引无变化，已核验当前发布版本")
                            report_levels(report, pub["memories"], ())
                        return job
            if automatic and (
                job["state"] == "failed" or job["next_retry"] > time.time()
            ):
                return job

            attempt = 0 if job["state"] == "succeeded" or force else job["attempt"]

            def update(state, retry=0, error=None):
                self.execute(
                    "UPDATE spark_persona_core_sync_task SET updated_at=current_timestamp,state=%s,attempt_count=%s,next_retry_at=%s,error_message=%s WHERE owner_id=%s AND version=%s",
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
                    """INSERT INTO spark_persona_core_sync_pending_user(owner_id,changed_at,priority)
                    VALUES(%s,clock_timestamp() AT TIME ZONE 'UTC',%s)
                    ON DUPLICATE KEY UPDATE NOTHING""",
                    (self.owner, priority),
                )
                published = self.get("published")
                previous = published or self.get("sync_base")
                self.set("sync_base", previous)
                self.set("published", None)
            try:
                if report:
                    report(f"准备版本 {v}，核对已有记忆")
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
                if report:
                    report(f"开始计算画像，读取 {len(docs)} 个来源对象")
                summary_inputs, claims = build(
                    self,
                    docs,
                    plan if retry else (None if force else previous),
                    report=report,
                    cached_facts=cached,
                    work=work,
                    states=states,
                    resources=resources,
                    generate=generate,
                    priority=priority,
                )
                if v != self.version():
                    raise RuntimeError("加工期间源发生变化")
                dates = {
                    k: {"occurred_at": v[1], "source_code": v[0]}
                    for k, v in work.index.items()
                }
                revisions = annotate(self, claims, plan if retry else previous, dates)
                with self.write():
                    if work.updates:
                        self.execute(
                            """UPDATE spark_persona_core_profile_compute_state SET dirty=true,status='running'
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
                if report:
                    report(f"写入并核对记忆，候选 {len(claims)} 条")
                mapping = self.engine.reconcile(
                    claims,
                    partial=work.partial,
                    previous={"memories": subset},
                    journal=journal,
                    existing=existing,
                    resources=resources,
                )
                if report:
                    report("准备发布画像并按来源版本回写 is_flash")
                fields = profile_fields(
                    {mid: c for mid, c in mapping.items() if c["kind"] == "profile"}
                )
                with self.write():
                    if self.version() != v or journal.watermark() != journal.mark:
                        update("superseded")
                        raise RuntimeError("过时任务禁止发布")
                    if (
                        lease_id := getattr(resources, "lease_id", None)
                    ) and not self.execute(
                        "SELECT 1 FROM spark_persona_core_schedule_lease WHERE execution_id=%s AND owner_id=%s AND expires_at>extract(epoch FROM clock_timestamp()) FOR UPDATE",
                        (lease_id, self.owner),
                    ).fetchone():
                        raise DeferredCall()
                    progress = work.commit()
                    journal.confirm(mapping, previous)
                    self.set("sync_plan", None)
                    self.set("profile_revisions", revisions)
                    published_memories = work.carry | {
                        mid: manifest_entry(c) for mid, c in mapping.items()
                    }
                    self.set(
                        "published",
                        {
                            "version": v,
                            "summary_inputs": summary_inputs,
                            "source_hashes": source_hashes,
                            **progress,
                            "memories": published_memories,
                            "as_of": self.now.isoformat(),
                        },
                    )
                    self.execute(
                        "DELETE FROM spark_persona_core_sync_pending_user WHERE owner_id=%s",
                        (self.owner,),
                    )
                    acknowledge(self)
                    update("succeeded")
            except DeferredCall:
                with self.write():
                    self.execute(
                        "UPDATE spark_persona_core_profile_compute_state SET status='pending' WHERE owner_id=%s AND status='running'",
                        (self.owner,),
                    )
                    self.execute(
                        "UPDATE spark_persona_core_sync_task SET state='queued',attempt_count=%s,next_retry_at=0 WHERE owner_id=%s AND version=%s",
                        (attempt, self.owner, v),
                    )
                raise
            except Exception as exc:
                n = attempt
                with self.write():
                    self.execute(
                        "UPDATE spark_persona_core_profile_compute_state SET status='failed' WHERE owner_id=%s AND status='running'",
                        (self.owner,),
                    )
                    if self.version() != v or journal.watermark() != journal.mark:
                        update("superseded")
                        journal.audit("superseded", diagnostic(exc))
                    else:
                        journal.audit(
                            "retry_wait" if n < 3 else "failed", diagnostic(exc)
                        )
                        update(
                            "retry_wait" if n < 3 else "failed",
                            time.time() + [5, 30, 120, 0][min(n, 3)],
                            diagnostic(exc),
                        )
                raise
            else:
                if report:
                    report_levels(report, published_memories, work.updates)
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
