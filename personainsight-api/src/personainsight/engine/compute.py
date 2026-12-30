"""Incremental working set and atomic per-object checkpoints for the site worker."""

import os
from collections import defaultdict
from datetime import timedelta

from personainsight.core.config import digest, timestamp
from personainsight.engine.knowledge import restore
from personainsight.engine.lifecycle.policy import category, deadline, state_key
from personainsight.models.registry import (
    BY_NAME,
    CONFIG_VERSION,
    INTEREST_INPUTS,
    OBSERVATIONS,
    PROFILES,
    SOURCES,
)


def definitions():
    return {
        kind: {k: digest(rule.model_dump()) for k, rule in values.items()}
        for kind, values in (
            ("source", SOURCES),
            ("observation", OBSERVATIONS),
            ("profile", PROFILES),
        )
    }


def source(key, row):
    if key.startswith("relation:"):
        return "relation"
    definition = BY_NAME.get(category(row))
    return definition.code if definition else "identity"


def descriptor(key, row):
    end = deadline(row)
    state = state_key(row)
    return [
        source(key, row),
        row.get("occurred_at"),
        end.isoformat() if end else None,
        digest(state) if state else None,
    ]


def guard(site, *, legacy=False):
    return digest(
        [
            *([] if legacy else ["two-stage-v1"]),
            site.subject,
            site.get("blocked", []),
            site.get("revoked", []),
            os.getenv("EMBEDDING_MODEL"),
            os.getenv("VECTOR_DIMENSION"),
            os.getenv("LLM_MODEL"),
        ]
    )


def version(site, *, legacy=False):
    # Source writes and the event log share a transaction. Only future intra-day
    # boundaries need a separate clock check between consecutive publications.
    mark = site.execute(
        "SELECT coalesce(max(event_no),0) FROM spark_persona_core_source_change_log WHERE owner_id=%s",
        (site.owner,),
    ).fetchone()[0]
    if getattr(site, "_edges_mark", None) != mark:
        clock = site.get("sync_clock", {})
        edges = clock.get("edges", {})
        if clock.get("mark") != mark:
            if "mark" in clock:
                changed = {
                    r[0]
                    for r in site.execute(
                        "SELECT DISTINCT source_id FROM spark_persona_core_source_change_log WHERE owner_id=%s AND event_no>%s",
                        (site.owner, clock["mark"]),
                    )
                }
                for k in changed:
                    edges.pop(k, None)
                docs = site.visible(changed)
            else:
                docs = site.visible()
            for k, row in docs.items():
                times = [row[f] for f in ("occurred_at", "valid_until") if row.get(f)]
                if times:
                    edges[k] = times
        site._edges = edges
        site._edges_mark = mark
    now = site.now
    return snapshot_version(site, mark, now, site._edges, legacy=legacy)


def snapshot_version(site, mark, now, edges, *, legacy=False):
    future = sorted((k, t) for k, ts in edges.items() for t in ts if timestamp(t) > now)
    return digest(
        [
            "site-time-v7",
            guard(site, legacy=legacy),
            CONFIG_VERSION,
            sorted(INTEREST_INPUTS),
            mark,
            now.date().isoformat(),
            future,
            site.articles,
            site.get("withdrawn", []),
        ]
    )


class Work:
    def __init__(self, site, prior, mark, full):
        self.site = site
        self.mark = mark
        self.now = site.now
        self.old = prior or {}
        self.rows = {}
        self.reused = defaultdict(list)
        self.updates = {}
        self.carry = {}
        self.working = set()
        self.targets = set()
        self.models = set()
        self.definitions = definitions()
        previous = self.old.get("definitions", {})

        def changed(kind):
            current = self.definitions[kind]
            prior = previous.get(kind, {})
            return {
                k
                for k in current.keys() | prior.keys()
                if current.get(k) != prior.get(k)
            }

        rule_changes = changed("observation")
        profile_changes = changed("profile")
        self.order = self.old.get("observation_order", {})
        self.index = dict(self.old.get("source_index", {}))
        self.partial = bool(
            not full
            and self.index
            and len(next(iter(self.index.values()))) == 4
            and self.old.get("guard") == guard(site)
            and not changed("source")
            and timestamp(self.old["as_of"]) <= self.now
        )
        for kind, key, token, output, due, dirty in site.execute(
            "SELECT object_type,object_code,input_hash,output_hash,next_compute_at,dirty FROM spark_persona_core_profile_compute_state WHERE owner_id=%s",
            (site.owner,),
        ):
            if not dirty:
                self.rows[kind, key] = (token, output, due)
        self.changed = set()
        if self.partial:
            self.changed = {
                r[0]
                for r in site.execute(
                    "SELECT source_id FROM spark_persona_core_source_change_log WHERE owner_id=%s AND confirmed_at IS NULL AND event_no<=%s",
                    (site.owner, mark),
                )
            }
            new = site.visible(self.changed)
            types = {source(k, r) for k, r in new.items()}
            # A state transition can bring back an older record of the same entity.
            peers = {digest(state_key(r)) for r in new.values() if state_key(r)}
            keys = set(self.changed)
            before = timestamp(self.old["as_of"])
            for k, (code, at, end, state) in self.index.items():
                if k in self.changed or any(
                    t and before < timestamp(t) <= self.now for t in (at, end)
                ):
                    types.add(code)
                    keys.add(k)
                    if state:
                        peers.add(state)
            if self.old.get("articles") != digest(site.articles):
                types.update(
                    INTEREST_INPUTS
                    | {"like", "share", "post_comment", "publish", "comment"}
                )
            self.working.update(types & INTEREST_INPUTS)
            for rule in OBSERVATIONS.values():
                prev = self.rows.get(("observation", rule.code))
                if rule.enabled and (
                    rule.code in rule_changes
                    or types.intersection(rule.sources)
                    or not prev
                    or (prev[2] and prev[2] <= self.now)
                ):
                    self.targets.add(rule.code)
                    self.working.update(rule.sources)
            if "technical_interest" in rule_changes:
                types.update(INTEREST_INPUTS)
                self.working.update(INTEREST_INPUTS)
            for model in PROFILES.values():
                prev = self.rows.get(("profile", model.code))
                if model.enabled and (
                    model.code in profile_changes
                    or (self.targets | rule_changes).intersection(model.observations)
                    or types.intersection(model.sources)
                    or not prev
                    or (prev[2] and prev[2] <= self.now)
                ):
                    self.models.add(model.code)
                    self.working.update(model.sources)
            if self.working & INTEREST_INPUTS:
                self.working.update(INTEREST_INPUTS)
            keys.update(
                k
                for k, (code, _, _, state) in self.index.items()
                if code in self.working or state in peers
            )
            self.docs = site.visible(keys)
            for k in keys:
                self.index.pop(k, None)
        else:
            self.targets = {o.code for o in OBSERVATIONS.values() if o.enabled}
            self.models = {p.code for p in PROFILES.values() if p.enabled}
            self.index = {}
            self.docs = site.visible()
        self.needed = self.targets.union(
            *(PROFILES[k].observations for k in self.models)
        )
        self.preference_work = (
            not self.partial
            or "interaction_preference" in rule_changes
            or any(
                OBSERVATIONS[code].calculator == "interaction_preference"
                for code in self.targets
            )
        )
        self.topic_work = not self.partial or bool(self.working & INTEREST_INPUTS)
        self.index.update({k: descriptor(k, row) for k, row in self.docs.items()})
        self.hashes = dict(self.old.get("source_hashes", {})) if self.partial else {}
        for k in self.changed:
            self.hashes.pop(k, None)
        self.hashes.update({k: digest(r) for k, r in self.docs.items()})

    def existing(self, states):
        if not self.partial:
            return self.site.engine.rows()
        ids = []
        unused = {
            rule.name
            for k, rule in OBSERVATIONS.items()
            if rule.enabled and k not in self.needed
        }
        untouched = {
            k for k, model in PROFILES.items() if k not in self.models and model.enabled
        }
        for mid, c in self.old["memories"].items():
            if c["kind"] == "fact":
                key = c["refs"][0]
                if key not in self.changed and (
                    key not in states or states[key] == c["metadata"]["status"]
                ):
                    self.carry[mid] = c
                    continue
            elif (
                (c["kind"] == "observation" and c["field"] in unused)
                or (c["kind"] == "profile" and c["field"] in untouched)
                or (
                    c["kind"] == "memory"
                    and c["field"] == "interests"
                    and not self.topic_work
                )
                or (
                    c["kind"] == "memory"
                    and c["field"] == "preferences"
                    and not self.preference_work
                )
            ) and not self.changed.intersection(c["refs"]):
                self.carry[mid] = c
                continue
            ids.append(mid)
        rows = self.site.engine.lookup(ids)
        for row in rows:
            entry = self.old["memories"][row["id"]]
            if entry["kind"] != "fact":
                claim = restore(entry, row)
                self.reused[entry["kind"], entry["field"]].append(
                    {k: v for k, v in claim.items() if k != "metadata"}
                )
        # Withdrawals can remove rows before this lookup. Never reuse a partial group.
        absent = set(ids) - {r["id"] for r in rows}
        for mid in absent:
            c = self.old["memories"][mid]
            if c["kind"] != "fact":
                self.reused.pop((c["kind"], c["field"]), None)
        if absent and any(
            self.old["memories"][mid]["kind"] != "fact" for mid in absent
        ):
            # A withdrawal may purge a derived row before we can restore it.
            # Rebuild its inputs when they aren't already in this working set.
            for mid in absent:
                claim = self.old["memories"][mid]
                if claim["kind"] == "observation" and not any(
                    OBSERVATIONS[k].name == claim["field"] for k in self.targets
                ):
                    raise RuntimeError("观察索引缺失，需完整对账")
        return rows

    def cached(self, kind, rule, token):
        if not self.partial:
            return None
        old = self.rows.get((kind, rule.code))
        values = self.reused[kind, rule.name if kind == "observation" else rule.code]
        if old and (token is None or token == old[0]) and old[1] == output_hash(values):
            if kind == "observation":
                rank = {key: i for i, key in enumerate(self.order.get(rule.code, []))}
                values.sort(key=lambda item: rank.get(result_key(item), len(rank)))
            if old[2] and old[2] <= self.now:
                self.record(kind, rule, old[0], values)
            return values
        return None

    def record(self, kind, rule, token, values):
        if kind == "observation":
            self.order[rule.code] = [result_key(v) for v in values]
        upcoming = []
        for code, at, end, _ in self.index.values():
            if code not in rule.sources:
                continue
            for t in (at, end):
                if t and timestamp(t) > self.now:
                    upcoming.append(timestamp(t))
        if (
            getattr(rule, "calculator", None) in ("technical_interest", "active_days")
            or getattr(rule, "generator", None) == "interests"
        ):
            upcoming.append(self.site.today + timedelta(days=1))
        self.updates[kind, rule.code] = (
            rule.version,
            token,
            output_hash(values),
            min(upcoming, default=None),
        )

    def commit(self):
        site = self.site
        for (kind, code), (rev, token, out, due) in self.updates.items():
            site.execute(
                """INSERT INTO spark_persona_core_profile_compute_state(owner_id,object_type,object_code,rule_version,input_hash,output_hash,last_event_no,next_compute_at,status)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'succeeded')
            ON DUPLICATE KEY UPDATE rule_version=excluded.rule_version,input_hash=excluded.input_hash,
            output_hash=excluded.output_hash,last_event_no=excluded.last_event_no,last_compute_at=current_timestamp,
            next_compute_at=excluded.next_compute_at,dirty=false,status='succeeded'""",
                (site.owner, kind, code, rev, token, out, self.mark, due),
            )
        for kind, definitions in (("profile", PROFILES), ("observation", OBSERVATIONS)):
            site.execute(
                "DELETE FROM spark_persona_core_profile_compute_state WHERE owner_id=%s AND object_type=%s AND object_code NOT IN %s",
                (
                    site.owner,
                    kind,
                    tuple(k for k, r in definitions.items() if r.enabled) or ("",),
                ),
            )
        edges = {
            k: [t for t in ts if timestamp(t) > self.now]
            for k, ts in site._edges.items()
        }
        site.set(
            "sync_clock",
            {"mark": self.mark, "edges": {k: v for k, v in edges.items() if v}},
        )
        return {
            "source_index": self.index,
            "definitions": self.definitions,
            "observation_order": {
                k: v
                for k, v in self.order.items()
                if k in OBSERVATIONS and OBSERVATIONS[k].enabled
            },
            "guard": guard(site),
            "articles": digest(site.articles),
            "config": CONFIG_VERSION,
        }


def result_key(value):
    return digest({**value, "refs": sorted(set(value["refs"]))})


def output_hash(values):
    return digest(sorted(result_key(v) for v in values))
