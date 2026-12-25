"""Isolated live writes with failure injection, no production tenant accesses."""

import os
from unittest.mock import patch
from uuid import uuid4

from personainsight.core.config import configure
from personainsight.repositories.changes import apply, current
from personainsight.repositories.database import transaction
from personainsight.repositories.journal import exclusive
from personainsight.services.site import Site
from personainsight.workers.scheduler import sweep


def verify_native_rollback(site, mid):
    """Inject a failure after SDK deletion in the isolated test subject."""
    from mem0 import Memory
    from personainsight.providers import vector_store as opengauss_store
    from personainsight.providers.memory.mem0 import history
    from personainsight.providers.memory.mem0.site_config import configuration

    opengauss_store.register()
    history.register()
    sdk = Memory.from_config(configuration())
    try:
        original = sdk.get(mid)
        assert original["user_id"] == site.subject
        before = sdk.history(mid)
        try:
            with transaction():
                sdk.delete(memory_id=mid)
                assert sdk.get(mid) is None
                assert any(
                    e["event"] == "DELETE" and e["old_memory"] == original["memory"]
                    for e in sdk.history(mid)
                )
                sdk.db.purge_history(mid)
                assert not sdk.history(mid)
                raise TimeoutError("Injected before deletion commit")
        except TimeoutError:
            pass
        assert sdk.get(mid) == original and sdk.history(mid) == before
        print(
            "PASS rollback of native vector deletion, DELETE history and purge",
            flush=True,
        )
    finally:
        sdk.close()


def check(site, other):
    key = "event:incremental"
    body = {
        "action": "view",
        "event_id": "incremental",
        "article_id": "A06",
        "title_at_event": "同步验证",
        "occurred_at": "2026-12-20T12:00:00+08:00",
    }
    insert = {"op": "INSERT", "version": 1, "id": key, "body": body}
    update = {
        **insert,
        "op": "UPDATE",
        "version": 2,
        "body": {**body, "article_id": "A09", "title_at_event": "修订记录"},
    }
    delete = {"op": "DELETE", "version": 3, "id": key}
    try:
        apply(site, [insert, delete])
    except ValueError:
        assert current(site, key) == 0 and key not in site.visible()
    else:
        raise AssertionError("Out-of-order version accepted")
    assert apply(site, [insert])["accepted"] == 1
    assert apply(site, [insert])["duplicates"] == 1
    with exclusive(site, False):
        assert other.sync(automatic=True)["state"] == "busy"
    print("PASS atomic batch rollback, replay and database exclusion", flush=True)
    site.sync()
    first = site.publication()["memories"]
    initial = {
        mid for mid, c in first.items() if key in c["refs"] and c["kind"] == "fact"
    }
    assert initial
    apply(site, [update])
    try:
        site.manifest()
    except RuntimeError:
        pass
    else:
        raise AssertionError("Invalid snapshot still readable")
    site.sync()
    second = site.publication()["memories"]
    changed = {mid for mid, c in second.items() if key in c["refs"]}
    assert initial <= changed
    mid = next(iter(initial))
    assert second[mid]["metadata"]["article_id"] == "A09"
    history = site.engine.history(mid)
    assert [h["event"] for h in history] == ["ADD", "UPDATE"]
    assert history[-1]["old_memory"] == first[mid]["text"]
    assert history[-1]["new_memory"] == second[mid]["text"]
    stable = {
        mid for mid, c in first.items() if c["kind"] == "fact" and mid not in initial
    }
    assert stable <= second.keys()
    print(
        "PASS native UPDATE, retained fact ID and verified ADD/UPDATE spark_persona_core_memory_history",
        flush=True,
    )
    verify_native_rollback(site, mid)
    apply(site, [delete])
    native = site.engine.request

    def interrupted(method, path, **kwargs):
        if path == "/site/index/purge":
            raise TimeoutError("Injected before purge")
        return native(method, path, **kwargs)

    with patch.object(site.engine, "request", interrupted):
        try:
            site.sync()
        except TimeoutError:
            pass
        else:
            raise AssertionError("Missing purge")
    assert site.get("published") is None and site.job()["state"] == "retry_wait"
    assert (
        site.execute(
            "SELECT count(*) FROM spark_persona_core_memory_delete_task WHERE owner_id=%s AND completed_at IS NULL",
            (site.owner,),
        ).fetchone()[0]
        >= 1
    )
    site.sync()
    after = site.publication()["memories"]
    assert stable <= after.keys() and not changed.intersection(after)
    assert all(not site.engine.history(mid) for mid in changed)
    assert (
        apply(site, [insert, update, delete])["duplicates"] == 3
        and key not in site.visible()
    )
    assert site.execute(
        "SELECT synced_version,deleted FROM spark_persona_core_sync_source_state WHERE owner_id=%s AND source_id=%s",
        (site.owner, key),
    ).fetchone() == (3, True)
    print(
        "PASS deletion compensation, no resurrection, unrelated IDs retained",
        flush=True,
    )

    # Change the source after the remote write but just before publication.
    reconcile = site.engine.reconcile

    def race(*args, **kwargs):
        result = reconcile(*args, **kwargs)
        other.ingest_events([{**body, "event_id": "later"}])
        return result

    with patch.object(site.engine, "reconcile", race):
        try:
            site.sync(force=True)
        except RuntimeError as exc:
            assert "过时" in str(exc)
        else:
            raise AssertionError("Superseded snapshot accepted")
    assert not site.get("published")
    jobs = list(sweep(audit=True))
    assert len(jobs) == 1 and jobs[0]["state"] == "succeeded", jobs
    assert any(
        "event:later" in c["refs"] for c in site.publication()["memories"].values()
    )
    assert not site.execute(
        "SELECT 1 FROM spark_persona_core_source_change_log WHERE owner_id=%s AND confirmed_at IS NULL",
        (site.owner,),
    ).fetchone()
    print(
        "PASS concurrent write, superseded publication blocked, worker recovered",
        flush=True,
    )

    site.ingest_events([{**body, "event_id": "response-lost"}])
    written = []

    def lost(method, path, **kwargs):
        response = native(method, path, **kwargs)
        if (
            path == "/memories"
            and kwargs.get("json", {}).get("metadata", {}).get("document_id")
            == "event:response-lost"
        ):
            written.extend(r["id"] for r in response["results"])
            raise TimeoutError("Injected after HTTP commit")
        return response

    with patch.object(site.engine, "request", lost):
        try:
            site.sync()
        except TimeoutError:
            pass
        else:
            raise AssertionError("No write to interrupt")
    assert written
    site.sync()
    assert set(written) <= site.manifest()["memories"].keys()
    print("PASS lost write response, IDs reused on retry", flush=True)

    # Remove one test-tenant vector while retaining its history to exercise repair.
    from personainsight.providers.memory.mem0.site_config import configuration

    table = configuration()["vector_store"]["config"]["collection_name"]
    missing = written[0]
    with transaction() as cur:
        cur.execute(
            f"DELETE FROM {table} WHERE subject=%s AND id=%s", (site.subject, missing)
        )
        assert cur.rowcount == 1
    assert site.engine.history(missing)
    assert next(iter(sweep(audit=True)))["state"] == "succeeded"
    recovered = site.publication()["memories"]
    assert missing not in recovered and not site.engine.history(missing)
    assert any("event:response-lost" in c["refs"] for c in recovered.values())
    print(
        "PASS periodic audit repaired missing fact and cleared orphan history",
        flush=True,
    )
    old = site.publication()["memories"]
    target = "chat:S01:C01"
    related = {mid for mid, c in old.items() if target in c["refs"]}
    assert related and any(old[mid]["kind"] != "fact" for mid in related)
    site.withdraw(target)
    site.sync()
    new = site.publication()["memories"]
    assert not related.intersection(new)
    assert not any(target in c["refs"] for c in new.values())
    assert all(not site.engine.history(mid) for mid in related)
    assert {
        mid for mid, c in old.items() if c["kind"] == "fact" and mid not in related
    } <= new.keys()
    print(
        "PASS dependent derived memories purged, unrelated facts preserved", flush=True
    )


def run():
    configure()
    with patch.dict(os.environ, MEM0_TENANT="sync-test-" + uuid4().hex):
        site = Site()
        other = Site()
        try:
            check(site, other)
        finally:
            other.db.close()
            other.engine.close()
            site.engine.reconcile([])
            site.engine.close()
            site.db.close()
            with transaction() as cur:
                for table in (
                    "spark_persona_core_source_change_log",
                    "spark_persona_core_sync_source_state",
                    "spark_persona_core_memory_delete_task",
                    "spark_persona_core_memory_source_ref",
                    "spark_persona_core_sync_audit_log",
                    "spark_persona_core_sync_task",
                    "spark_persona_core_source_record",
                    "spark_persona_core_sync_user_state",
                    "spark_persona_core_source_revision",
                    "spark_persona_core_sync_pending_user",
                ):
                    cur.execute(f"DELETE FROM {table} WHERE owner_id=%s", (site.owner,))


if __name__ == "__main__":
    run()
