"""Durable per-owner sync boundaries. Never hold the source row lock across HTTP."""

from contextlib import contextmanager

from personainsight.core.config import encode
from personainsight.repositories.changes import remember
from personainsight.repositories.db_driver import atomic, execute_values


@contextmanager
def exclusive(site, automatic):
    fn = "pg_try_advisory_lock" if automatic else "pg_advisory_lock"
    acquired = site.execute(
        f"SELECT {fn}(2013,hashtext(%s))", (site.subject,)
    ).fetchone()[0]
    if automatic and not acquired:
        yield False
        return
    try:
        yield True
    finally:
        site.execute("SELECT pg_advisory_unlock(2013,hashtext(%s))", (site.subject,))


class Journal:
    def __init__(self, site, version):
        self.site = site
        self.version = version
        self.counts = {"inserted": 0, "updated": 0, "deleted": 0, "kept": 0}
        self.mark = self.watermark()

    def watermark(self):
        return self.site.execute(
            "SELECT coalesce(max(event_no),0) FROM spark_persona_core_source_change_log WHERE owner_id=%s",
            (self.site.owner,),
        ).fetchone()[0]

    def audit(self, state, error=None):
        self.site.execute(
            """INSERT INTO spark_persona_core_sync_audit_log(owner_id,version,watermark,state,counters,error_message)
          VALUES(%s,%s,%s,%s,%s,%s)""",
            (
                self.site.owner,
                self.version,
                self.mark,
                state,
                encode(self.counts),
                error,
            ),
        )

    def purge(self, ids):
        site = self.site
        if ids:
            with atomic(site.db), site.db.cursor() as cur:
                execute_values(
                    cur,
                    """INSERT INTO spark_persona_core_memory_delete_task(owner_id,subject,memory_id)
                    VALUES %s ON DUPLICATE KEY UPDATE NOTHING""",
                    [(site.owner, site.subject, mid) for mid in set(ids)],
                )
        if site.execute(
            """SELECT 1 FROM spark_persona_core_memory_delete_task WHERE owner_id=%s AND subject=%s
            AND completed_at IS NULL LIMIT 1""",
            (site.owner, site.subject),
        ).fetchone():
            result = site.engine.purge(site.owner)
            self.counts["deleted"] += result["deleted"]

    def recover(self, previous):
        site = self.site
        removed = set(site.get("withdrawn", [])) - set(site.get("cleaned", []))
        ids = set()
        if removed:
            ids = {
                mid
                for mid, c in (previous or {}).get("memories", {}).items()
                if removed.intersection(c["refs"])
            }
            ids.update(
                r[0]
                for r in site.execute(
                    """SELECT memory_id FROM spark_persona_core_memory_source_ref
                WHERE owner_id=%s AND source_id IN %s""",
                    (site.owner, tuple(removed)),
                )
            )
            # A new record can exist remotely even if its POST response was lost.
            plan = site.get("sync_plan") or {}
            keys = {
                c["write_key"]
                for c in plan.get("memories", {}).values()
                if removed.intersection(c["refs"])
            }
            if keys:
                ids.update(
                    row["id"]
                    for row in site.engine.rows()
                    if (row.get("metadata") or {}).get("write_key") in keys
                )
        self.purge(ids)

    def cached_facts(self, previous, existing, hashes):
        from personainsight.engine.knowledge import restore

        cached = {}
        previous = previous or {}
        prior = previous.get("source_hashes", {})
        changed = {
            row[0]
            for row in self.site.execute(
                "SELECT source_id FROM spark_persona_core_sync_source_state WHERE owner_id=%s AND source_version<>synced_version",
                (self.site.owner,),
            )
        }
        for row in existing:
            entry = previous.get("memories", {}).get(row["id"])
            if not entry or entry["kind"] != "fact":
                continue
            key = entry["refs"][0]
            if key in changed or key not in hashes or prior.get(key) != hashes[key]:
                continue
            try:
                claim = restore(entry, row)
            except RuntimeError:
                continue  # Recompute corrupt facts from the authoritative document.
            cached[key] = {k: v for k, v in claim.items() if k != "metadata"}
        return cached

    def track(self, mid, claim):
        # A PUT may finish before its response is lost. Preserve the new dependency first.
        with self.site.db.cursor() as cur:
            remember(cur, self.site.owner, {mid: claim})

    def confirm(self, mapping, previous):
        site = self.site
        site.execute(
            """UPDATE spark_persona_core_sync_task
               SET state='superseded',next_retry_at=0,updated_at=current_timestamp
               WHERE owner_id=%s AND version<>%s
                 AND state IN ('queued','running','retry_wait')""",
            (site.owner, self.version),
        )
        before = (previous or {}).get("memories", {})
        with site.db.cursor() as cur:
            remember(
                cur,
                site.owner,
                {
                    mid: c
                    for mid, c in mapping.items()
                    if mid not in before or before[mid]["refs"] != c["refs"]
                },
            )
        site.execute(
            """UPDATE spark_persona_core_source_change_log SET confirmed_at=current_timestamp
            WHERE owner_id=%s AND event_no<=%s AND confirmed_at IS NULL""",
            (site.owner, self.mark),
        )
        site.execute(
            """UPDATE spark_persona_core_sync_source_state SET synced_version=source_version
            WHERE owner_id=%s AND synced_version<>source_version""",
            (site.owner,),
        )
        site.set("cleaned", site.get("withdrawn", []))
        site.set("sync_base", None)
        self.audit("succeeded")
